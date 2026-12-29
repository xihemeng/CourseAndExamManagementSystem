"""Exercise the migrated PostgreSQL schema, including rejected writes."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.models import (
    Assignment,
    Class,
    Course,
    CourseClass,
    Enrollment,
    Question,
    Submission,
    SubmissionAnswer,
    User,
)

START = datetime(2026, 1, 1, tzinfo=UTC)
END = START + timedelta(hours=1)


def save[T: Base](session: Session, row: T) -> T:
    session.add(row)
    session.flush()
    return row


def assert_rejected(session: Session, row: Base, constraint: str) -> None:
    # Roll back just the rejected statement so we can verify the original rows.
    with pytest.raises(IntegrityError) as error:
        with session.begin_nested():
            save(session, row)
    assert error.value.orig.diag.constraint_name == constraint


def user(role, class_id=None):
    return User(
        username=f"schema_{role}",
        name=role,
        password_hash="unused-in-schema-tests",
        role=role,
        class_id=class_id,
    )


def task(course_id, *, kind="test", target=None, end=END):
    return Assignment(
        course_id=course_id,
        target_class_id=target,
        type=kind,
        title="期中",
        starts_at=START,
        ends_at=end,
    )


def question(assignment_id, *, score=10):
    return Question(
        assignment_id=assignment_id,
        position=1,
        content="写出循环次数",
        knowledge_point="循环",
        max_score=score,
    )


@pytest.fixture
def course(db_session):
    teacher = save(db_session, user("teacher"))
    return save(db_session, Course(name="程序设计", teacher_id=teacher.id))


@pytest.fixture
def student(db_session, course):
    group = save(db_session, Class(code="schema_a", name="一班"))
    save(db_session, CourseClass(course_id=course.id, class_id=group.id))
    return save(db_session, user("student", group.id))


def test_tables_and_knowledge_point_index(db_session):
    schema = inspect(db_session.connection())
    assert Base.metadata.tables.keys() <= set(schema.get_table_names())
    indexes = schema.get_indexes("questions")
    assert any(index["column_names"] == ["knowledge_point"] for index in indexes)


@pytest.mark.parametrize("role", ["student", "teacher", "admin", "unknown"])
def test_invalid_role_and_class_combinations(db_session, role):
    group = save(db_session, Class(code="schema_a", name="一班"))
    invalid_class = group.id if role in ("teacher", "admin") else None
    assert_rejected(db_session, user(role, invalid_class), "ck_users_role_class")


def test_duplicate_enrollment(db_session, course, student):
    fields = dict(course_id=course.id, student_id=student.id, class_id=student.class_id)
    enrollment = save(db_session, Enrollment(**fields))
    assert enrollment.enrolled_at.tzinfo is not None
    assert_rejected(db_session, Enrollment(**fields), "uq_enrollments_course_id_student_id")
    assert db_session.scalars(select(Enrollment).filter_by(**fields)).all() == [enrollment]


def test_enrollment_must_match_both_course_and_student(db_session, course):
    group = save(db_session, Class(code="schema_a", name="一班"))
    other = save(db_session, Class(code="schema_b", name="二班"))
    learner = save(db_session, user("student", group.id))
    save(db_session, CourseClass(course_id=course.id, class_id=other.id))
    assert_rejected(
        db_session,
        Enrollment(course_id=course.id, student_id=learner.id, class_id=group.id),
        "fk_enrollments_course_id_class_id",
    )
    assert_rejected(
        db_session,
        Enrollment(course_id=course.id, student_id=learner.id, class_id=other.id),
        "fk_enrollments_student_id_class_id",
    )


def test_assignment_scope_and_time(db_session, course, student):
    save(db_session, task(course.id, kind="homework"))
    save(db_session, task(course.id, target=student.class_id))
    other = save(db_session, Class(code="schema_b", name="二班"))
    assert_rejected(
        db_session, task(course.id, target=other.id), "fk_assignments_course_id_target_class_id"
    )
    assert_rejected(db_session, task(-1), "fk_assignments_course_id")
    assert_rejected(db_session, task(course.id, end=START), "ck_assignments_time_range")
    assert_rejected(db_session, task(course.id, kind="other"), "ck_assignments_type")


def test_question_position_and_points(db_session, course):
    exam = save(db_session, task(course.id))
    assert_rejected(db_session, question(exam.id, score=0), "ck_questions_positive_max_score")
    save(db_session, question(exam.id))
    assert_rejected(db_session, question(exam.id), "uq_questions_assignment_id_position")


def test_duplicate_submission(db_session, course, student):
    exam = save(db_session, task(course.id))
    fields = dict(assignment_id=exam.id, student_id=student.id)
    first = save(db_session, Submission(**fields))
    assert first.status == "submitted" and first.total_score is None and first.graded_at is None
    assert first.submitted_at.tzinfo is not None
    assert_rejected(db_session, Submission(**fields), "uq_submissions_assignment_id_student_id")
    assert db_session.scalars(select(Submission).filter_by(**fields)).all() == [first]


def test_answer_cannot_mix_assignments(db_session, course, student):
    exam = save(db_session, task(course.id))
    other = save(db_session, task(course.id))
    paper = save(db_session, Submission(assignment_id=exam.id, student_id=student.id))
    foreign_question = save(db_session, question(other.id))
    fields = dict(submission_id=paper.id, question_id=foreign_question.id)
    assert_rejected(
        db_session,
        SubmissionAnswer(**fields, assignment_id=exam.id),
        "fk_submission_answers_question_id_assignment_id",
    )
    assert_rejected(
        db_session,
        SubmissionAnswer(**fields, assignment_id=other.id),
        "fk_submission_answers_submission_id_assignment_id",
    )


def test_grading_distinguishes_ungraded_and_zero(db_session, course, student):
    exam = save(db_session, task(course.id))
    item = save(db_session, question(exam.id))
    assert_rejected(
        db_session,
        Submission(assignment_id=exam.id, student_id=student.id, total_score=0),
        "ck_submissions_grading",
    )
    paper = save(db_session, Submission(assignment_id=exam.id, student_id=student.id))
    fields = dict(assignment_id=exam.id, submission_id=paper.id, question_id=item.id)
    assert_rejected(
        db_session, SubmissionAnswer(**fields, score=0), "ck_submission_answers_grading"
    )
    answer = save(db_session, SubmissionAnswer(**fields))
    assert answer.answer_text == "" and answer.score is None and answer.is_correct is None
    assert_rejected(
        db_session, SubmissionAnswer(**fields), "uq_submission_answers_submission_id_question_id"
    )
    paper.status, paper.graded_at, paper.total_score = "graded", END, Decimal("0")
    answer.score, answer.is_correct = Decimal("0"), False
    db_session.commit()
    assert paper.total_score == 0 and answer.score == 0 and answer.is_correct is False
