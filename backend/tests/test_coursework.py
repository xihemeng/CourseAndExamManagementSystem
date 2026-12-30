"""Gate 4 exercises the public HTTP contract against the migrated test database."""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.api.deps import get_db
from app.core.security import create_access_token
from app.main import create_app
from app.models import Class, Enrollment, Submission, SubmissionAnswer, User
from app.repositories import submissions as papers
from app.services import attachments, common

START = datetime(2026, 6, 1, 9, tzinfo=UTC)
END = START + timedelta(hours=1)
TICK = timedelta(microseconds=1)
QUESTIONS = [
    {"position": 1, "content": "循环几次？", "knowledge_point": "循环", "max_score": 6.5},
    {"position": 2, "content": "返回什么？", "knowledge_point": "函数", "max_score": 3.5},
]


class School:
    def __init__(self, client, groups, users):
        self.client = client
        self.groups = groups
        self.users = users
        self.time = START - timedelta(minutes=10)
        self.course_id = None
        self.headers = {
            name: {"Authorization": f"Bearer {create_access_token(uid)}"}
            for name, uid in users.items()
        }

    def call(self, who, method, path, expected=200, **kwargs):
        response = self.client.request(
            method, "/api/v1" + path, headers=self.headers.get(who, {}), **kwargs
        )
        assert response.status_code == expected, (
            path,
            response.status_code,
            response.text[:300],
        )
        if expected != 204:
            return response.json()

    def course(self, *classes, teacher="teacher"):
        payload = {"name": "程序设计", "class_ids": [self.groups[c] for c in classes]}
        return self.call(teacher, "POST", "/courses", 201, json=payload)["id"]

    def enroll(self, name="alice", expected=201):
        return self.call(name, "POST", f"/courses/{self.course_id}/enroll", expected)

    def draft(self, **fields):
        data = {
            "course_id": self.course_id,
            "type": "homework",
            "title": "编程练习",
            "starts_at": START.isoformat(),
            "ends_at": END.isoformat(),
            "questions": QUESTIONS,
            **fields,
        }
        return self.call("teacher", "POST", "/assignments", 201, json=data)

    def task(self, **fields):
        task = self.draft(**fields)
        return self.call("teacher", "POST", f"/assignments/{task['id']}/publish")

    def submit(
        self,
        task,
        expected=200,
        *,
        who="alice",
        texts=("五次", "3"),
        file=None,
        confirmed=True,
        answers=None,
    ):
        if answers is None:
            answers = [
                {"question_id": q["id"], "answer_text": text}
                for q, text in zip(task["questions"], texts, strict=True)
            ]
        return self.call(
            who,
            "POST",
            f"/assignments/{task['id']}/submissions",
            expected,
            data={"answers": json.dumps(answers), "confirmed": str(confirmed).lower()},
            files={"file": ("../练习.txt", file)} if file is not None else None,
        )

    def grade(self, paper, expected=200, *, who="teacher", points=(6.5, 2.25)):
        scores = [
            {"question_id": a["question_id"], "score": value}
            for a, value in zip(paper["answers"], points, strict=True)
        ]
        return self.call(
            who, "POST", f"/submissions/{paper['id']}/grade", expected, json=scores
        )


@pytest.fixture
def school(db_session, monkeypatch, tmp_path):
    groups = {code: Class(code=code, name=code + "班") for code in "ABC"}
    db_session.add_all(groups.values())
    db_session.flush()
    roles = {"teacher": "teacher", "other": "teacher", "admin": "admin"}
    classes = {"alice": "A", "bob": "B", "late": "A", "outsider": "C"}
    users = [
        User(
            username=name,
            name=name,
            password_hash="unused",
            role=roles.get(name, "student"),
            class_id=groups[classes[name]].id if name in classes else None,
        )
        for name in [*roles, *classes]
    ]
    db_session.add_all(users)
    db_session.flush()
    ids = {u.username: u.id for u in users}
    class_ids = {key: row.id for key, row in groups.items()}
    db_session.commit()
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app, raise_server_exceptions=False) as client:
        school = School(client, class_ids, ids)
        monkeypatch.setattr(common, "now", lambda: school.time)
        monkeypatch.setattr(attachments, "UPLOADS", tmp_path)
        yield school


@pytest.fixture
def lesson(school):
    school.course_id = school.course("A", "B")
    school.enroll()
    return school


def test_course_management_and_enrollment(school, db_session):
    s = school
    a, b, c = s.groups.values()
    s.call(None, "GET", "/classes", 401)
    s.call("alice", "GET", "/classes", 403)
    s.call("admin", "GET", "/courses", 403)
    assert [g["id"] for g in s.call("teacher", "GET", "/classes")] == [a, b, c]
    data = {"name": "编程", "class_ids": [a]}
    s.call("alice", "POST", "/courses", 403, json=data)
    s.call("teacher", "POST", "/courses", 422, json={**data, "teacher_id": s.users["other"]})
    s.call("teacher", "POST", "/courses", 400, json={**data, "class_ids": [2147483647]})
    assert s.call("teacher", "GET", "/courses") == []
    s.course_id = s.course("A")
    path = f"/courses/{s.course_id}"
    assert s.call("other", "GET", "/courses") == s.call("bob", "GET", "/courses") == []
    s.enroll("bob", 403)
    s.call("other", "PATCH", path, 403, json={"name": "越权"})
    change = s.call("teacher", "PATCH", path, json={"name": "新课", "class_ids": [b, b]})
    assert change["teacher_id"] == s.users["teacher"]
    assert change["name"] == "新课" and [g["id"] for g in change["classes"]] == [a, b]
    assert s.call("alice", "GET", "/courses")[0]["enrolled"] is False
    assert s.enroll()["class_id"] == a
    s.enroll(expected=409)
    assert db_session.scalar(select(func.count()).select_from(Enrollment)) == 1
    assert s.call("alice", "GET", "/courses")[0]["enrolled"] is True
    s.enroll("bob")
    s.enroll("outsider", 403)
    s.call("other", "GET", path + "/students", 403)
    s.call("alice", "GET", path + "/students", 403)
    s.call("teacher", "GET", path + f"/students?class_id={c}", 403)
    assert len(s.call("teacher", "GET", path + "/students")) == 2
    roster = s.call("teacher", "GET", path + f"/students?class_id={b}")
    assert [student["username"] for student in roster] == ["bob"]


def test_draft_edit_publish_and_visibility(lesson):
    s = lesson
    s.enroll("bob")
    a = s.groups["A"]
    draft = s.draft(questions=[], target_class_id=a, type="test")
    path = f"/assignments/{draft['id']}"
    assert draft["status"] == "draft" and draft["max_score"] == 0
    assert s.call("teacher", "GET", "/assignments?status=draft") == [
        {k: v for k, v in draft.items() if k != "questions"}
    ]
    assert s.call("alice", "GET", "/assignments") == []
    s.call("alice", "GET", path, 403)
    s.call("teacher", "POST", path + "/publish", 409)
    s.call("other", "GET", path, 403)
    s.call("other", "PATCH", path, 403, json={"type": "homework"})
    s.call("teacher", "PATCH", path, 400, json={"ends_at": START.isoformat()})
    s.call("teacher", "PATCH", path, 422, json={"ends_at": "2026-06-01T12:00:00"})
    s.call("teacher", "PATCH", path, 403, json={"target_class_id": s.groups["C"]})
    s.call("teacher", "PATCH", path, 403, json={"course_id": s.course("A", teacher="other")})
    s.call("teacher", "PATCH", path, 400, json={"questions": [QUESTIONS[0]] * 2})
    updated = s.call("teacher", "PATCH", path, json={"questions": QUESTIONS, "title": "小测"})
    assert updated["title"] == "小测" and updated["max_score"] == 10
    task = s.call("teacher", "POST", path + "/publish")
    assert task["status"] == "scheduled"
    assert s.call("alice", "GET", path)["questions"] == []
    assert s.call("bob", "GET", "/assignments") == []
    assert s.call("other", "GET", "/assignments") == []
    s.call("teacher", "POST", path + "/close", 409)
    s.call("teacher", "PATCH", path, 409, json={"target_class_id": None})
    s.call("teacher", "POST", path + "/publish", 409)
    s.time = START
    assert s.call("alice", "GET", path)["questions"] == task["questions"]
    filters = f"?course_id={s.course_id}&type=test&status=active"
    assert [t["id"] for t in s.call("alice", "GET", "/assignments" + filters)] == [task["id"]]
    assert s.call("alice", "GET", "/assignments?type=homework") == []
    assert s.call("alice", "GET", "/assignments?status=closed") == []
    for who in ("bob", "late"):
        s.call(who, "GET", path, 403)
        s.call(who, "GET", path + "/submissions/me", 403)
        s.submit(task, 403, who=who)
    s.call("teacher", "GET", path + f"/submissions?class_id={s.groups['B']}", 403)
    assert len(s.call("teacher", "GET", path + "/submissions")) == 1
    s.time = END
    expired = s.draft()
    s.call("teacher", "POST", f"/assignments/{expired['id']}/publish", 409)


@pytest.mark.parametrize("kind", ["homework", "test"])
def test_half_open_time_window(lesson, kind):
    s = lesson
    task = s.task(type=kind)
    path = f"/assignments/{task['id']}"
    s.time = START - TICK
    s.submit(task, 409)
    s.time = START
    first = s.submit(task)
    assert first["status"] == "submitted"
    s.time = END - TICK
    s.enroll("bob")
    s.submit(task, who="bob")
    s.time = END
    s.submit(task, 409)
    assert s.call("alice", "GET", path)["status"] == "closed"
    s.call("teacher", "POST", path + "/close", 409)
    s.enroll("late")
    assert s.call("late", "GET", path)["submission_status"] == "not_required"
    assert len(s.call("teacher", "GET", path + "/submissions")) == 2
    assert s.grade(first)["total_score"] == 8.75


def test_test_requires_confirmation_and_preserves_first_answers(lesson, db_session):
    s = lesson
    s.time = START
    task = s.task(type="test")
    path = f"/assignments/{task['id']}"
    s.submit(task, 400, confirmed=False)
    s.submit(task, 400, file=b"no")
    s.call("alice", "GET", path + "/submissions/me", 404)
    first = s.submit(task)
    s.time += TICK
    s.submit(task, 409, texts=("changed", "changed"))
    assert s.call("alice", "GET", path + "/submissions/me") == first
    assert db_session.scalar(select(func.count()).select_from(Submission)) == 1
    s.call("teacher", "POST", path + "/close")
    s.enroll("bob")
    assert len(s.call("teacher", "GET", path + "/grades")) == 1
    s.submit(task, 409, who="bob")


def test_homework_replaces_answers_and_file_atomically(
    lesson, db_session, tmp_path, monkeypatch
):
    s = lesson
    s.time = START
    task = s.task()
    path = f"/assignments/{task['id']}"
    first = s.submit(task, file=b"original")
    sid = first["id"]
    attachment = f"/api/v1/submissions/{sid}/attachment"
    assert first["has_attachment"] and "file_path" not in first
    assert first["file_name"] == "练习.txt"
    assert len(list(tmp_path.iterdir())) == 1
    for who in ("alice", "teacher"):
        response = s.client.get(attachment, headers=s.headers[who])
        assert response.content == b"original"
        assert "attachment" in response.headers["content-disposition"]
        assert unquote(response.headers["content-disposition"]).endswith("练习.txt")
    for who in ("bob", "other"):
        assert s.client.get(attachment, headers=s.headers[who]).status_code == 403
    s.call("bob", "GET", f"/submissions/{sid}", 403)
    s.call("other", "GET", f"/submissions/{sid}", 403)
    s.call("alice", "GET", f"/submissions/{sid}", 403)

    save = papers.save_answers

    def fail_after_flush(*args):
        save(*args)
        raise RuntimeError("simulated storage failure")

    with monkeypatch.context() as patch:
        patch.setattr(papers, "save_answers", fail_after_flush)
        s.submit(task, 500, texts=("x", "y"), file=b"failed")
    assert s.call("alice", "GET", path + "/submissions/me") == first
    assert [file.read_bytes() for file in tmp_path.iterdir()] == [b"original"]

    s.time += TICK
    second = s.submit(task, texts=("6", ""), file=b"new")
    assert second["id"] == sid and second["submitted_at"] != first["submitted_at"]
    assert [a["answer_text"] for a in second["answers"]] == ["6", ""]
    assert [file.read_bytes() for file in tmp_path.iterdir()] == [b"new"]
    assert s.client.get(attachment, headers=s.headers["teacher"]).content == b"new"
    final = s.submit(task, texts=("7", ""))
    assert not final["has_attachment"] and not list(tmp_path.iterdir())
    assert final["file_name"] is None
    assert s.client.get(attachment, headers=s.headers["alice"]).status_code == 404
    assert db_session.scalar(select(func.count()).select_from(Submission)) == 1
    assert db_session.scalar(select(func.count()).select_from(SubmissionAnswer)) == 2
    closed = s.call("teacher", "POST", path + "/close")
    assert closed["status"] == "closed" and closed["effective_ends_at"] == closed["closed_at"]
    s.submit(task, 409)
    s.grade(final, 400)
    assert s.grade(final, points=(6.5, 0))["total_score"] == 6.5


def test_answers_must_cover_the_right_task(lesson):
    s = lesson
    s.time = START
    task = s.task()
    other = s.task()
    paper = s.submit(task)
    first = {"question_id": task["questions"][0]["id"], "answer_text": "X"}
    foreign = {**first, "question_id": other["questions"][1]["id"]}
    for answers in ([], [first], [first, first], [first, foreign]):
        s.submit(task, 400, answers=answers)
    s.submit(task, 422, answers=[{**first, "score": 1}])
    path = f"/assignments/{task['id']}/submissions"
    s.call("alice", "POST", path, 422, data={"answers": "not JSON"})
    assert s.call("alice", "GET", path + "/me") == paper


def test_grading_rollback_after_flushed_scores(lesson, db_session, monkeypatch):
    s = lesson
    s.time = START
    paper = s.submit(s.task())
    s.time = END
    observed = []

    def fail_summary(db, paper_id):
        db.flush()
        observed.extend(
            db.scalars(select(SubmissionAnswer.score).filter_by(submission_id=paper_id))
        )
        raise RuntimeError("simulated summary failure")

    monkeypatch.setattr(papers, "sum_scores", fail_summary)
    assert s.grade(paper, 500) == {"detail": "服务器内部错误"}
    assert sorted(observed) == [Decimal("2.25"), Decimal("6.50")]
    db_session.expire_all()
    assert s.call("teacher", "GET", f"/submissions/{paper['id']}") == paper
    assert paper["status"] == "submitted" and paper["total_score"] is None
    assert [a["answer_text"] for a in paper["answers"]] == ["五次", "3"]
    assert all(a["score"] is a["is_correct"] is None for a in paper["answers"])


def test_invalid_grading_does_not_change_any_scores(lesson):
    s = lesson
    s.time = START
    task = s.task()
    paper = s.submit(task)
    other = s.task()
    s.time = END
    path = f"/submissions/{paper['id']}"
    one, two = ({"question_id": q["id"], "score": 2} for q in task["questions"])
    for scores, code in [
        ([one, {**two, "score": 3.51}], 400),
        ([one, {**two, "score": -1}], 422),
        ([one, {**two, "score": 1.001}], 422),
        ([one], 400),
        ([one, one], 400),
        ([one, {**two, "question_id": other["questions"][0]["id"]}], 400),
    ]:
        s.call("teacher", "POST", path + "/grade", code, json=scores)
        assert s.call("teacher", "GET", path) == paper
    graded = s.grade(paper)
    s.grade(paper, 400, points=(0, 4))
    assert s.call("teacher", "GET", path) == graded


@pytest.mark.parametrize("kind", ["test", "homework"])
def test_release_requires_complete_grading_and_hides_unreleased_scores(lesson, kind):
    s = lesson
    s.enroll("bob")
    s.enroll("late")
    s.time = START
    task = s.task(type=kind)
    path = f"/assignments/{task['id']}"
    release = path + "/publish-grades"
    first = s.submit(task)
    second = s.submit(task, who="bob")
    s.grade(first, 409)
    s.call("teacher", "POST", release, 409)
    s.call("other", "POST", path + "/close", 403)
    s.call("teacher", "POST", path + "/close")
    s.grade(first, 403, who="other")
    s.grade(first, 403, who="alice")
    s.call("other", "GET", path + "/grades", 403)
    s.call("alice", "GET", path + "/grades", 403)
    s.call("other", "POST", release, 403)
    s.grade(first)
    s.call("teacher", "POST", release, 409)
    before = s.call("alice", "GET", path + "/submissions/me")
    assert before["status"] == "graded" and before["graded_at"] is before["total_score"] is None
    assert all(a["score"] is a["is_correct"] is None for a in before["answers"])
    assert s.call("alice", "GET", "/students/me/grades") == []
    roster = s.call("teacher", "GET", path + "/submissions")
    assert {r["username"]: r["status"] for r in roster} == {
        "alice": "graded",
        "bob": "submitted",
        "late": "missing",
    }
    assert all("total_score" not in r for r in roster)
    group = s.call("teacher", "GET", path + f"/grades?class_id={s.groups['A']}")
    assert [r["total_score"] for r in group] == [8.75, None]
    assert s.grade(second, points=(0, 0))["total_score"] == 0
    graded = s.grade(first, points=(6.5, 2.75))
    s.call("teacher", "POST", release, 204)
    s.call("teacher", "POST", release, 409)
    s.grade(first, 409)
    assert s.call("alice", "GET", path + "/submissions/me") == graded
    (result,) = s.call("alice", "GET", "/students/me/grades")
    assert result["max_score"] == 10
    assert result["total_score"] == sum(a["score"] for a in result["answers"]) == 9.25
    assert [a["is_correct"] for a in result["answers"]] == [True, False]
    assert s.call("bob", "GET", "/students/me/grades")[0]["total_score"] == 0
    assert s.call("late", "GET", "/students/me/grades") == []


def test_no_submissions_cannot_release(lesson):
    s = lesson
    task = s.task()
    s.time = END
    s.call("teacher", "POST", f"/assignments/{task['id']}/publish-grades", 409)


def test_draft_can_replace_questions_and_clear_its_target(lesson):
    s = lesson
    s.enroll("bob")
    draft = s.draft(target_class_id=s.groups["A"])
    path = f"/assignments/{draft['id']}"
    changed = [
        {**QUESTIONS[1], "max_score": 0.2},
        {**QUESTIONS[0], "max_score": 0.1},
    ]
    edited = s.call(
        "teacher",
        "PATCH",
        path,
        json={"questions": changed, "type": "test", "target_class_id": None},
    )
    assert edited["target_class_id"] is None and edited["type"] == "test"
    assert [q["position"] for q in edited["questions"]] == [1, 2]
    assert edited["max_score"] == 0.3
    s.time = START
    task = s.call("teacher", "POST", path + "/publish")
    paper = s.submit(task, who="bob")
    s.time = END
    s.grade(paper, points=(0.1, 0.2))
    s.call("teacher", "POST", path + "/publish-grades", 204)
    (result,) = s.call("bob", "GET", "/students/me/grades")
    assert result["max_score"] == result["total_score"] == 0.3


def test_openapi_describes_form_answers_and_course_patch():
    with TestClient(create_app()) as client:
        spec = client.get("/openapi.json").json()
        path = "/api/v1/assignments/{id}/submissions"
        submit = spec["paths"][path]["post"]
        body = submit["requestBody"]["content"]["multipart/form-data"]["schema"]
        schemas = spec["components"]["schemas"]
        form = schemas[body["$ref"].split("/")[-1]]
        assert form["required"] == ["answers"]
        assert set(form["properties"]) == {"answers", "confirmed", "file"}
        answers = form["properties"]["answers"]
        assert answers["type"] == "string" and "contentMediaType" not in answers
        assert answers["contentSchema"]["items"]["$ref"].endswith("/AnswerInput")
        assert set(schemas["AnswerInput"]["required"]) == {"question_id", "answer_text"}
        assert "file_path" not in schemas["SubmissionInfo"]["properties"]
        assert submit["security"] == [{"OAuth2PasswordBearer": []}]
        response = client.options(
            "/api/v1/courses/1",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "PATCH",
                "Access-Control-Request-Headers": "Authorization,Content-Type",
            },
        )
        assert response.status_code == 200
        assert "PATCH" in response.headers["access-control-allow-methods"]


def test_admin_class_management(school):
    s = school
    url = "/admin/classes"
    data = {"name": "软件工程一班", "code": "SE01"}
    for who in ("teacher", "alice"):
        s.call(who, "POST", url, 403, json=data)
        s.call(who, "DELETE", f"{url}/{s.groups['A']}", 403)
        s.call(who, "PATCH", f"{url}/{s.groups['A']}", 403, json={"name": "一班"})
    s.call("admin", "POST", url, 422, json={**data, "code": "  "})
    group = s.call("admin", "POST", url, 201, json=data)
    s.call("admin", "POST", url, 409, json=data)
    path = f"{url}/{group['id']}"
    s.call("admin", "PATCH", path, json={"name": "新班级"})
    assert s.call("teacher", "GET", "/classes")[-1]["name"] == "新班级"
    s.call("admin", "DELETE", path, 204)
    s.call("admin", "DELETE", f"{url}/{s.groups['A']}", 409)
    group = s.call("admin", "POST", url, 201, json=data)
    s.groups["D"] = group["id"]
    s.course("D")
    s.call("admin", "DELETE", f"{url}/{group['id']}", 409)
    rows = s.call("admin", "GET", url)
    assert rows[-1]["course_count"] == 1 and rows[0]["student_count"] == 2


def test_admin_only_roster_adjustments(lesson):
    s = lesson
    assert s.call("admin", "GET", "/admin/courses")[0]["id"] == s.course_id
    url = f"/admin/courses/{s.course_id}/students"
    roster = s.call("admin", "GET", url)
    assert {r["username"]: r["status"] for r in roster} == {
        "alice": "enrolled",
        "bob": "available",
        "late": "available",
    }
    for who in ("teacher", "alice", "other"):
        s.call(who, "GET", url, 403)
        for action in ("add", "restore", "withdraw"):
            s.call(who, "POST", f"{url}/{s.users['alice']}", 403, json={"action": action})
    for who, status in (("outsider", 403), ("teacher", 404), ("bob", 204), ("bob", 409)):
        s.call("admin", "POST", f"{url}/{s.users[who]}", status, json={"action": "add"})
    assert len(s.call("teacher", "GET", f"/courses/{s.course_id}/students")) == 2
    assert s.call("bob", "GET", "/courses")[0]["enrolled"]


def test_withdrawal_keeps_papers_and_excludes_absent_deadlines(lesson):
    s = lesson
    url = f"/admin/courses/{s.course_id}/students/{s.users['alice']}"
    s.time = START
    task = s.task()
    missed = s.task()
    paper = s.submit(task, file=b"history")
    path = f"/assignments/{task['id']}"
    other = f"/assignments/{missed['id']}"
    s.time += timedelta(minutes=5)
    s.call("admin", "POST", url, 204, json={"action": "withdraw"})
    s.call("admin", "POST", url, 409, json={"action": "withdraw"})
    s.enroll(expected=403)
    assert s.call("alice", "GET", "/courses") == s.call("alice", "GET", "/assignments") == []
    assert s.call("teacher", "GET", f"/courses/{s.course_id}/students") == []
    s.call("alice", "GET", path, 403)
    s.call("alice", "GET", f"/submissions/{paper['id']}/attachment", 403)
    s.submit(task, 403)
    s.time = END + TICK
    assert s.call("teacher", "GET", other + "/grades") == []
    assert len(s.call("teacher", "GET", path + "/grades")) == 1
    s.grade(paper)
    s.call("teacher", "POST", path + "/publish-grades", 204)
    assert s.call("alice", "GET", "/students/me/grades")[0]["total_score"] == 8.75
    s.call("admin", "POST", url, 204, json={"action": "restore"})
    assert s.call("teacher", "GET", other + "/grades") == []
    assert s.call("alice", "GET", other)["submission_status"] == "not_required"
    assert s.call("alice", "GET", path + "/submissions/me")["file_name"] == "练习.txt"
    assert s.call("alice", "GET", "/courses")[0]["enrolled"]


def test_safe_attachment_name_and_legacy_fallback(lesson, db_session):
    assert attachments.safe_name("C:\\folder\\试卷 1.docx") == "试卷 1.docx"
    assert attachments.safe_name("..") is None
    assert attachments.safe_name("a\n标记.pdf") == "a_标记.pdf"
    s = lesson
    s.time = START
    sid = s.submit(s.task(), file=b"old")["id"]
    db_session.get(Submission, sid).file_name = None
    db_session.commit()
    response = s.client.get(f"/api/v1/submissions/{sid}/attachment", headers=s.headers["alice"])
    assert response.content == b"old"
    assert f"submission-{sid}.bin" in response.headers["content-disposition"]
