"""Gate 5 uses its own hand-calculated examples in the rollback-only test database."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.deps import get_db
from app.core.security import create_access_token
from app.main import create_app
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

START = datetime(2026, 6, 1, 9, tzinfo=UTC)
DAY = timedelta(days=1)
QUESTIONS = (("循环", 60), ("函数", 40))


class Sample:
    def __init__(self, db, client):
        self.db = db
        self.client = client
        self.first = self.add(Class(code="A", name="一班")).id
        self.second = self.add(Class(code="B", name="二班")).id
        self.teacher = self.user("教师", role="teacher")
        self.course = self.new_course()

    def add(self, row):
        self.db.add(row)
        self.db.flush()
        return row

    def new_course(self):
        course = self.add(Course(name="程序设计", teacher_id=self.teacher))
        for group in (self.first, self.second):
            self.add(CourseClass(course_id=course.id, class_id=group))
        return course.id

    def user(self, name, group=None, role="student"):
        return self.add(
            User(username=name, name=name, password_hash="unused", role=role, class_id=group)
        ).id

    def enroll(self, student, group, when=START - 10 * DAY, course=None):
        self.add(
            Enrollment(
                course_id=course or self.course,
                student_id=student,
                class_id=group,
                enrolled_at=when,
            )
        )

    def new_task(self, questions=QUESTIONS, *, start=START, published=True, **fields):
        end = start + timedelta(hours=1)
        task = self.add(
            Assignment(
                **{
                    "course_id": self.course,
                    "type": "test",
                    "title": "课堂测验",
                    "starts_at": start,
                    "ends_at": end,
                    "published_at": start,
                    "grades_published_at": end + DAY if published else None,
                    **fields,
                }
            )
        )
        for position, (point, maximum) in enumerate(questions, 1):
            self.add(
                Question(
                    assignment_id=task.id,
                    position=position,
                    content=f"第 {position} 题",
                    knowledge_point=point,
                    max_score=maximum,
                )
            )
        return task

    def submit(self, task, student, scores=None):
        questions = self.db.scalars(
            select(Question).filter_by(assignment_id=task.id).order_by(Question.position)
        ).all()
        paper = self.add(
            Submission(
                assignment_id=task.id,
                student_id=student,
                submitted_at=task.starts_at + timedelta(minutes=5),
                status="graded" if scores is not None else "submitted",
                total_score=sum(scores) if scores is not None else None,
                graded_at=task.ends_at if scores is not None else None,
            )
        )
        if scores is None:
            scores = [None] * len(questions)
        for q, score in zip(questions, scores, strict=True):
            self.add(
                SubmissionAnswer(
                    assignment_id=task.id,
                    submission_id=paper.id,
                    question_id=q.id,
                    answer_text="" if score == 0 else "作答",
                    score=score,
                    is_correct=score == q.max_score if score is not None else None,
                )
            )
        return paper.id

    def request(self, method, path, user, expected=200, **kwargs):
        headers = {"Authorization": "Bearer " + create_access_token(user)} if user else {}
        response = self.client.request(method, "/api/v1" + path, headers=headers, **kwargs)
        assert response.status_code == expected, (path, response.text)
        if expected != 204:
            return response.json()

    def get(self, path, user, expected=200):
        return self.request("GET", path, user, expected)

    def questions(self, task, group, expected=200):
        return self.get(
            f"/assignments/{task.id}/analysis/questions?class_id={group}", self.teacher, expected
        )

    def summary(self, task, group, expected=200):
        return self.get(
            f"/courses/{self.course}/analysis?class_id={group}&assignment_id={task.id}",
            self.teacher,
            expected,
        )

    def personal(self, student, expected=200):
        return self.get(f"/students/me/analysis?course_id={self.course}", student, expected)

    def graded_group(self, task, papers):
        for index, scores in enumerate(papers):
            student = self.user(f"考生{index}", self.first)
            self.enroll(student, self.first)
            self.submit(task, student, scores)


@pytest.fixture
def sample(db_session):
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as client:
        s = Sample(db_session, client)
        s.a = s.user("甲", s.first)
        s.b = s.user("乙", s.first)
        s.c = s.user("丙", s.second)
        s.absent = s.user("丁", s.first)
        for student in (s.a, s.b, s.absent):
            s.enroll(student, s.first)
        s.enroll(s.c, s.second)
        s.task = s.new_task()
        s.submit(s.task, s.a, (60, 40))
        s.submit(s.task, s.b, (60, 0))
        s.submit(s.task, s.c, (0, 20))
        yield s


def test_fixture_matches_published_grades(sample):
    s = sample
    path = f"/assignments/{s.task.id}/grades"
    rows = s.get(path, s.teacher)
    assert {r["student_id"]: r["total_score"] for r in rows} == {
        s.a: 100, s.b: 60, s.c: 20, s.absent: None,
    }
    for student, scores in [(s.a, [60, 40]), (s.b, [60, 0]), (s.c, [0, 20])]:
        (grade,) = s.get("/students/me/grades", student)
        assert grade["assignment_id"] == s.task.id
        assert grade["max_score"] == 100
        assert [a["score"] for a in grade["answers"]] == scores
    assert s.get("/students/me/grades", s.absent) == []


def test_fixed_class_and_question_statistics(sample):
    s = sample
    first = s.summary(s.task, s.first)
    assert first["required_count"] == 3
    assert first["missing_count"] == 1
    assert first["pending_count"] == 0
    assert first["graded_count"] == 2
    assert first["avg_score"] == 80
    assert [band["count"] for band in first["score_distribution"]] == [0, 1, 0, 0, 1]
    assert first["weak_knowledge_points"][0] == {
        "knowledge_point": "函数", "answer_count": 2, "correct_count": 1, "correct_rate": 0.5,
    }
    questions = s.questions(s.task, s.first)
    assert [q["position"] for q in questions] == [1, 2]
    assert [q["knowledge_point"] for q in questions] == ["循环", "函数"]
    assert [q["answer_count"] for q in questions] == [2, 2]
    assert [q["avg_score"] for q in questions] == [60, 20]
    assert [q["correct_rate"] for q in questions] == [1, 0.5]
    assert all(q["discrimination"] is None for q in questions)

    second = s.summary(s.task, s.second)
    assert second["required_count"] == second["graded_count"] == 1
    assert second["avg_score"] == 20
    assert [band["count"] for band in second["score_distribution"]] == [1, 0, 0, 0, 0]
    blank, partial = s.questions(s.task, s.second)
    assert blank["answer_count"] == partial["answer_count"] == 1
    assert blank["avg_score"] == blank["correct_rate"] == 0
    assert partial["avg_score"] == 20 and partial["correct_rate"] == 0


def test_personal_trend_order_weighting_and_course_isolation(sample):
    s = sample
    hw = s.new_task(
        (("循环", 5), ("循环", 5), ("函数", 10)),
        start=START - DAY, type="homework", target_class_id=s.first,
    )
    s.submit(hw, s.b, (5, 0, 10))
    other = s.new_course()
    s.enroll(s.b, s.first, course=other)
    s.submit(s.new_task(course_id=other), s.b, (0, 0))
    s.submit(s.new_task(published=False), s.b, (60, 40))

    mine = s.personal(s.b)
    assert mine["course_id"] == s.course
    trend = mine["trend"]
    assert [r["assignment_id"] for r in trend] == [hw.id, s.task.id]
    assert [r["type"] for r in trend] == ["homework", "test"]
    assert [r["total_score"] for r in trend] == [15, 60]
    assert [r["max_score"] for r in trend] == [20, 100]
    assert [r["score_rate"] for r in trend] == [0.75, 0.6]
    points = {row["knowledge_point"]: row for row in mine["knowledge_points"]}
    assert points["循环"]["answer_count"] == 3
    assert points["循环"]["correct_count"] == 2
    assert points["循环"]["correct_rate"] == pytest.approx(2 / 3)
    assert points["函数"]["correct_rate"] == 0.5
    assert s.personal(s.c)["trend"][0]["score_rate"] == 0.2
    assert s.personal(s.absent) == {"course_id": s.course, "knowledge_points": [], "trend": []}


def test_pending_missing_zero_and_unpublished_are_distinct(sample):
    s = sample
    task = s.new_task(published=False)
    s.submit(task, s.b)
    result = s.summary(task, s.first)
    assert result["required_count"] == 3
    assert result["missing_count"] == 2
    assert result["pending_count"] == 1
    assert result["graded_count"] == 0
    assert result["avg_score"] is None
    assert result["weak_knowledge_points"] == []
    assert [b["count"] for b in result["score_distribution"]] == [0] * 5
    questions = s.questions(task, s.first)
    assert len(questions) == 2
    for q in questions:
        assert q["answer_count"] == q["correct_count"] == 0
        assert q["avg_score"] is q["correct_rate"] is q["discrimination"] is None

    s.submit(task, s.absent, (0, 0))
    result = s.summary(task, s.first)
    assert result["graded_count"] == result["pending_count"] == result["missing_count"] == 1
    assert result["avg_score"] == 0
    assert result["score_distribution"][0]["count"] == 1
    for q in s.questions(task, s.first):
        assert q["answer_count"] == 1 and q["avg_score"] == q["correct_rate"] == 0
    assert s.personal(s.absent) == {"course_id": s.course, "knowledge_points": [], "trend": []}


def test_regrade_and_publish_update_teacher_then_student_analysis(sample):
    s = sample
    task = s.new_task(type="homework", published=False)
    paper = s.submit(task, s.absent)
    path = f"/submissions/{paper}"
    answers = s.get(path, s.teacher)["answers"]
    for scores in [(60, 20), (0, 0)]:
        payload = [
            {"question_id": answer["question_id"], "score": score}
            for answer, score in zip(answers, scores, strict=True)
        ]
        s.request("POST", path + "/grade", s.teacher, json=payload)
        assert s.summary(task, s.first)["avg_score"] == sum(scores)
        assert [q["avg_score"] for q in s.questions(task, s.first)] == list(scores)
        assert s.personal(s.absent)["trend"] == []
        assert s.personal(s.absent)["knowledge_points"] == []
    s.request("POST", f"/assignments/{task.id}/publish-grades", s.teacher, 204)
    mine = s.personal(s.absent)
    assert [p["correct_rate"] for p in mine["knowledge_points"]] == [0, 0]
    (entry,) = mine["trend"]
    assert entry["assignment_id"] == task.id
    assert entry["score_rate"] == entry["total_score"] == 0


@pytest.mark.parametrize("early", [False, True])
def test_roster_uses_exclusive_effective_deadline(sample, early):
    s = sample
    cutoff = START + timedelta(minutes=20 if early else 60)
    task = s.new_task(published=False, closed_at=cutoff if early else None)
    for delta in (-1, 0, 1):
        student = s.user(f"边界{delta}", s.first)
        s.enroll(student, s.first, cutoff + timedelta(microseconds=delta))
    summary = s.summary(task, s.first)
    assert summary["required_count"] == summary["missing_count"] == 4
    roster = s.get(f"/assignments/{task.id}/grades?class_id={s.first}", s.teacher)
    assert sorted(r["username"] for r in roster if "边界" in r["username"]) == ["边界-1"]


def test_empty_roster_has_no_phantom_student(sample):
    s = sample
    task = s.new_task(start=START - 15 * DAY, published=False)
    result = s.summary(task, s.first)
    for status in ("required", "missing", "pending", "graded"):
        assert result[f"{status}_count"] == 0
    assert result["avg_score"] is None and result["weak_knowledge_points"] == []
    assert all(q["answer_count"] == 0 for q in s.questions(task, s.first))


def test_analysis_roles_and_resource_scope(sample):
    s = sample
    other = s.user("另一位教师", role="teacher")
    admin = s.user("管理员", role="admin")
    outsider = s.user("未选课", s.first)
    group = s.add(Class(code="C", name="未开课班级")).id
    targeted = s.new_task(target_class_id=s.first, published=False)
    s.questions(targeted, s.second, 403)
    s.summary(targeted, s.second, 403)
    s.questions(s.task, group, 403)
    s.summary(s.task, group, 403)
    s.summary(s.new_task(course_id=s.new_course()), s.first, 403)
    s.personal(outsider, 403)
    s.personal(s.teacher, 403)
    s.personal(admin, 403)
    s.personal(None, 401)
    for path in (
        f"/assignments/{s.task.id}/analysis/questions?class_id={s.first}",
        f"/courses/{s.course}/analysis?class_id={s.first}&assignment_id={s.task.id}",
    ):
        s.get(path, None, 401)
        for user in (s.a, other, admin):
            s.get(path, user, 403)
    assert s.get(
        f"/students/me/analysis?course_id={s.course}&student_id={s.a}", s.b
    ) == s.personal(s.b)
    s.get(f"/courses/{s.course}/analysis?assignment_id={s.task.id}", s.teacher, 422)
    s.get(f"/courses/{s.course}/analysis?class_id={s.first}", s.teacher, 422)
    s.get(f"/assignments/{s.task.id}/analysis/questions", s.teacher, 422)
    s.get("/students/me/analysis?course_id=0", s.a, 422)


def test_percentage_bins_use_unrounded_scores_and_include_both_endpoints(sample):
    s = sample
    task = s.new_task((("数组", 200),))
    scores = ["0", "119.99", "120", "139.99", "140", "159.99", "160", "179.99", "180", "200"]
    s.graded_group(task, [(Decimal(score),) for score in scores])
    result = s.summary(task, s.first)
    assert result["graded_count"] == 10
    assert result["missing_count"] == 3
    assert result["score_distribution"] == [
        {"range": "[0,60)", "count": 2},
        {"range": "[60,70)", "count": 2},
        {"range": "[70,80)", "count": 2},
        {"range": "[80,90)", "count": 2},
        {"range": "[90,100]", "count": 2},
    ]


def test_weakest_five_use_all_answers_and_stable_tie_breaking(sample):
    s = sample
    task = s.new_task(tuple((point, 1) for point in "AABCDEF"))
    s.submit(task, s.a, (1, 0, 0, 0, 0, 1, 1))
    s.submit(task, s.b, (0, 0, 0, 1, 1, 0, 1))
    weak = s.summary(task, s.first)["weak_knowledge_points"]
    assert [p["knowledge_point"] for p in weak] == list("BACDE")
    assert [p["correct_rate"] for p in weak] == [0, 0.25, 0.5, 0.5, 0.5]
    assert weak[1]["answer_count"] == 4


def test_discrimination_uses_only_graded_papers_and_can_be_negative(sample):
    s = sample
    task = s.new_task(published=False)
    s.submit(task, s.a)
    s.graded_group(
        task,
        [(0, 40), (50, 20), (60, 39), (50, 25), (0, 20), (50, 30), (60, 30), (50, 10)],
    )
    # Eight graded papers give two per group. The bottom pair alone has a full Q2.
    first, second = s.questions(task, s.first)
    assert first["answer_count"] == second["answer_count"] == 8
    assert first["discrimination"] == 1
    assert second["discrimination"] == -0.5


@pytest.mark.parametrize(
    "papers,expected",
    [
        ([(60, 40), (60, 0), (0, 30)], None),
        ([(60, 40), (60, 40), (0, 30), (0, 0)], None),
        ([(60, 40), (60, 0), (0, 20), (20, 0)], None),
        ([(60, 40), (60, 0), (30, 30), (0, 0)], 1),
        ([(60, 40)] * 2 + [(50, 10)] * 4 + [(0, 0)] * 2, 1),
    ],
)
def test_discrimination_rejects_only_ties_across_a_cutoff(sample, papers, expected):
    s = sample
    task = s.new_task()
    s.graded_group(task, papers)
    assert [q["discrimination"] for q in s.questions(task, s.first)] == [expected, expected]


def test_analysis_openapi_contract():
    with TestClient(create_app()) as client:
        assert "/openapi.json" in client.get("/docs").text
        spec = client.get("/openapi.json").json()
    for path, params in {
        "/assignments/{id}/analysis/questions": {"id", "class_id"},
        "/students/me/analysis": {"course_id"},
        "/courses/{id}/analysis": {"id", "class_id", "assignment_id"},
    }.items():
        operation = spec["paths"]["/api/v1" + path]["get"]
        assert operation["security"] == [{"OAuth2PasswordBearer": []}]
        assert {p["name"] for p in operation["parameters"] if p["required"]} == params
    schemas = spec["components"]["schemas"]
    for name, fields in {
        "QuestionAnalysis": ["avg_score", "correct_rate", "discrimination"],
        "ClassAnalysis": ["avg_score"],
    }.items():
        for field in fields:
            assert field in schemas[name]["required"]
            prop = schemas[name]["properties"][field]
            assert {t["type"] for t in prop["anyOf"]} == {"null", "number"}
    for name, field in (
        ("QuestionAnalysis", "correct_rate"),
        ("KnowledgePointStats", "correct_rate"),
        ("TrendEntry", "score_rate"),
        ("QuestionAnalysis", "discrimination"),
    ):
        prop = schemas[name]["properties"][field]
        number = prop["anyOf"][0] if "anyOf" in prop else prop
        assert number["maximum"] == 1
        assert number["minimum"] == (-1 if field == "discrimination" else 0)
        assert "～1" in prop["description"]
