"""Exercise the demo builder inside exam_test's rollback-only fixture."""

from collections import Counter

import pytest
from sqlalchemy import select

from app.core.errors import Forbidden
from app.core.security import verify_password
from app.db.base import Base
from app.models import Assignment, Class, Course, Question, Submission, SubmissionAnswer, User
from app.repositories import users
from app.schemas.submissions import AnswerInput
from app.services import analysis, assignments, courses, submissions
from scripts import demo_data
from scripts.seed import main, seed_base, seed_demo


@pytest.mark.parametrize(
    "env, database",
    [("test", "exam_demo"), ("development", "exam"), ("development", "exam_test")],
)
def test_demo_command_rejects_other_targets(monkeypatch, env, database):
    monkeypatch.setenv("APP_ENV", env)
    monkeypatch.setenv("DATABASE_URL", f"postgresql+psycopg://localhost/{database}")
    monkeypatch.setattr("sys.argv", ["scripts.seed", "--demo"])
    with pytest.raises(SystemExit, match="development|exam_demo"):
        main()


def test_demo_matches_rosters_grades_and_charts(db_session, credentials):
    db = db_session
    assert seed_demo(db, credentials("demo-password")) == {
        "classes": 2,
        "users": 23,
        "courses": 2,
        "enrollments": 20,
        "assignments": 6,
        "submissions": 40,
    }
    people = {u.username: u for u in db.scalars(select(User))}
    teacher, student = people["teacher1"], people["student1"]
    assert all(u.must_change_password for u in people.values())
    assert all("演示" not in t for t in db.scalars(select(Assignment.title)))
    assert all("演示" not in n for n in db.scalars(select(Course.name)))
    a, b = student.class_id, people["student2"].class_id
    assert Counter((u.role, u.class_id) for u in people.values()) == {
        ("teacher", None): 2,
        ("admin", None): 1,
        ("student", a): 10,
        ("student", b): 10,
    }
    assert verify_password("demo-password", people["c02_10"].password_hash)
    main_course, control = courses.list_courses(db, student)
    assert main_course.enrolled and control.enrolled
    assert [c.enrolled for c in courses.list_courses(db, people["c02_10"])] == [False]
    assert [len(courses.students(db, teacher, main_course.id, c)) for c in (a, b)] == [10, 9]
    assert [u.username for u in courses.students(db, people["teacher2"], control.id, a)] == [
        "student1"
    ]
    tasks = assignments.list_tasks(db, student, main_course.id, None, None)
    assert len(tasks) == 5
    assert Counter((t.type, t.status, t.submission_status) for t in tasks) == {
        ("homework", "closed", "graded"): 1,
        ("test", "closed", "graded"): 1,
        ("homework", "closed", "submitted"): 1,
        ("homework", "active", "missing"): 1,
        ("test", "active", "missing"): 1,
    }
    for task in tasks:
        detail = assignments.detail(db, student, task.id)
        assert [q.knowledge_point for q in detail.questions] == [
            "循环",
            "函数",
            "数组",
            "字符串",
            "文件操作",
        ]
        assert detail.max_score == 100
        assert (task.grades_published_at is not None) == (task.submission_status == "graded")
        if task.type == "test" and task.status == "active":
            assert task.target_class_id == a
            with pytest.raises(Forbidden):
                assignments.detail(db, people["student2"], task.id)
        else:
            assert task.target_class_id is None

    homework = next(t.id for t in tasks if t.type == "homework" and t.grades_published_at)
    for group, count, avg, bands, correct, weak in (
        (a, 10, 71.25, [2, 1, 2, 1, 2], [6, 6, 4, 4, 3], "文件操作"),
        (b, 9, 55, [4, 2, 1, 1, 0], [5, 3, 3, 1, 4], "字符串"),
    ):
        result = analysis.class_results(db, teacher, main_course.id, group, homework)
        assert result.required_count == count
        assert result.missing_count == count - 8
        assert result.graded_count == 8 and result.avg_score == avg
        assert [r.count for r in result.score_distribution] == bands
        assert result.weak_knowledge_points[0].knowledge_point == weak
        stats = analysis.questions(db, teacher, homework, group)
        assert [q.correct_count for q in stats] == correct
    personal = analysis.personal(db, student, main_course.id)
    assert [e.score_rate for e in personal.trend] == [0.5, 0.8]
    assert {p.knowledge_point: p.correct_rate for p in personal.knowledge_points} == {
        "循环": 1,
        "函数": 0.5,
        "数组": 1,
        "字符串": 0,
        "文件操作": 0.5,
    }
    assert [e.total_score for e in analysis.personal(db, student, control.id).trend] == [70]


def test_demo_papers_have_consistent_times_and_answers(db_session, monkeypatch, credentials):
    monkeypatch.setattr("scripts.seed.hash_password", lambda _: "unused")
    db = db_session
    seed_demo(db, credentials("demo-password"))
    papers = db.scalars(select(Submission)).all()
    assert Counter(p.status for p in papers) == {"graded": 33, "submitted": 7}
    for paper in papers:
        task = db.get(Assignment, paper.assignment_id)
        assert task.starts_at <= paper.submitted_at < task.ends_at
        answers = db.execute(
            select(SubmissionAnswer, Question)
            .join(Question, SubmissionAnswer.question_id == Question.id)
            .where(SubmissionAnswer.submission_id == paper.id)
        ).all()
        assert len(answers) == 5
        if paper.status == "graded":
            assert task.ends_at <= paper.graded_at <= task.grades_published_at
            assert paper.total_score == sum(a.score for a, _ in answers)
            for answer, question in answers:
                assert answer.is_correct == (answer.score == question.max_score)
                assert answer.answer_text or answer.score == 0
        else:
            assert paper.total_score is paper.graded_at is task.grades_published_at is None
            assert all(a.score is a.is_correct is None for a, _ in answers)


def _snapshot(db):
    return {
        table.name: db.execute(select(table).order_by(*table.primary_key)).all()
        for table in Base.metadata.sorted_tables
    }


def test_demo_preserves_base_renames_manual_submissions_and_enrollments(
    db_session, monkeypatch, credentials
):
    db = db_session
    monkeypatch.setattr("scripts.seed.hash_password", lambda password: f"test-{password}")
    assert seed_base(db, credentials("original")) == (2, 5)
    assert seed_demo(db, credentials("new"))["users"] == 18
    assert users.find_user(db, "student1").password_hash == "test-original"
    course = db.scalar(select(Course).filter_by(name=demo_data.MAIN))
    course.name = "教师已改名"
    courses.enroll(db, users.find_user(db, "c02_10"), course.id)
    for task in assignments.list_tasks(
        db, users.find_user(db, "teacher1"), course.id, None, "active"
    ):
        student = users.find_user(db, "c01_02" if task.type == "homework" else "student1")
        detail = assignments.detail(db, student, task.id)
        answers = [
            AnswerInput(question_id=q.id, answer_text="我的答案") for q in detail.questions
        ]
        submissions.submit(db, student, task.id, answers, True, None)
    before = _snapshot(db)
    db.commit()
    assert set(seed_demo(db, credentials("changed")).values()) == {0}
    assert _snapshot(db) == before


def test_demo_course_collision_rolls_back_the_whole_run(db_session, monkeypatch, credentials):
    monkeypatch.setattr("scripts.seed.hash_password", lambda _: "unused")
    db = db_session
    db.add(User(username="teacher2", name="已存在", role="teacher", password_hash="unused"))
    db.flush()
    db.add(Course(name=demo_data.CONTROL, teacher_id=users.find_user(db, "teacher2").id))
    db.commit()
    with pytest.raises(ValueError, match="Conflicting demo"):
        seed_demo(db, credentials("demo-password"))
    assert db.scalar(select(Class)) is None
    assert db.scalar(select(Submission)) is None
    assert db.scalars(select(Course.name)).all() == [demo_data.CONTROL]
