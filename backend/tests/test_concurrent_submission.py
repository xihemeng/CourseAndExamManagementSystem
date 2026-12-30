"""Two real PostgreSQL transactions race to submit the same test."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.schema import CreateSchema, DropSchema

from app.api.deps import get_db
from app.core.security import create_access_token
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.main import create_app
from app.models import Class, Submission, SubmissionAnswer, User
from app.repositories import courses as course_repo
from app.schemas.assignments import AssignmentCreate, QuestionInput
from app.schemas.courses import CourseCreate
from app.services import assignments, common, courses


@pytest.fixture
def isolated_engine(db_session):
    # Independent connections cannot see rows in the usual rollback fixture.
    # Use a private schema on the already verified test database for this race.
    schema = "race_" + uuid4().hex
    scoped = engine.execution_options(schema_translate_map={None: schema})
    with scoped.begin() as conn:
        conn.execute(CreateSchema(schema))
        Base.metadata.create_all(conn)
    try:
        yield scoped
    finally:
        with scoped.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))


def test_simultaneous_test_submissions_keep_only_the_winner(isolated_engine, monkeypatch):
    with SessionLocal(bind=isolated_engine) as db:
        group = Class(code="A", name="一班")
        teacher = User(username="t", name="教师", password_hash="unused", role="teacher")
        db.add_all([group, teacher])
        db.flush()
        student = User(
            username="s", name="学生", password_hash="unused", role="student", class_id=group.id
        )
        db.add(student)
        course = courses.create(db, teacher, CourseCreate(name="课程", class_ids=[group.id]))
        courses.enroll(db, student, course.id)
        question = QuestionInput(position=1, content="结果？", knowledge_point="循环", max_score=5)
        draft = assignments.create(
            db,
            teacher,
            AssignmentCreate(
                course_id=course.id,
                title="并发交卷",
                type="test",
                starts_at=common.now() - timedelta(minutes=1),
                ends_at=common.now() + timedelta(minutes=5),
                questions=[question],
            ),
        )
        task = assignments.publish(db, teacher, draft.id)
        headers = {"Authorization": "Bearer " + create_access_token(student.id)}

    def independent_db():
        with SessionLocal(bind=isolated_engine) as session:
            yield session

    barrier = Barrier(2, timeout=10)
    enrollment = course_repo.enrollment

    def simultaneous_enrollment_check(*args, **kwargs):
        barrier.wait()
        return enrollment(*args, **kwargs)

    monkeypatch.setattr(course_repo, "enrollment", simultaneous_enrollment_check)
    app = create_app()
    app.dependency_overrides[get_db] = independent_db

    def send(text):
        items = [{"question_id": task.questions[0].id, "answer_text": text}]
        response = client.post(
            f"/api/v1/assignments/{task.id}/submissions",
            headers=headers,
            data={"answers": json.dumps(items), "confirmed": "true"},
        )
        return response.status_code, text

    with TestClient(app) as client, ThreadPoolExecutor(max_workers=2) as pool:
        results = sorted(pool.map(send, ("first", "second")))
    assert [code for code, _ in results] == [200, 409]
    with SessionLocal(bind=isolated_engine) as db:
        assert db.scalars(select(Submission)).one().status == "submitted"
        assert db.scalars(select(SubmissionAnswer)).one().answer_text == results[0][1]
