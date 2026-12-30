import asyncio
import math
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import sessionmaker

from app.api.deps import get_db
from app.core.security import create_access_token
from app.main import create_app
from app.models import Class, Course, CourseClass, CourseMaterial, Enrollment, User
from app.services import attachments, common
from app.services.rag import config, embedding, generation, lexical, parsing, worker
from app.services.rag.fusion import fuse
from scripts.seed_rag import LESSON


@pytest.fixture
def env(db_session, monkeypatch, tmp_path):
    monkeypatch.setattr(attachments, "UPLOADS", tmp_path)
    monkeypatch.setattr(config, "rag_enabled", True)
    monkeypatch.setattr(config, "rag_retriever", "mock")
    monkeypatch.setattr(config, "rag_llm_mode", "mock")
    assert not config.rag_allow_external and not config.llm_api_key.get_secret_value()
    db = db_session
    groups = [Class(code=f"rag{i}", name=f"测试{i}") for i in range(2)]
    db.add_all(groups)
    db.flush()
    users = {}
    for name, role, group in [
        ("t", "teacher", None),
        ("other", "teacher", None),
        ("a", "admin", None),
        ("s", "student", 0),
        ("b", "student", 1),
        ("none", "student", 1),
        ("initial", "student", 0),
    ]:
        users[name] = User(
            username="rag_" + name,
            name=name,
            role=role,
            password_hash="unused",
            class_id=groups[group].id if group is not None else None,
            must_change_password=name == "initial",
        )
    db.add_all(users.values())
    db.flush()
    courses = [
        Course(teacher_id=users[name].id, name="课" + name) for name in ("t", "other")
    ]
    db.add_all(courses)
    db.flush()
    for c in courses:
        for group in groups:
            db.add(CourseClass(course_id=c.id, class_id=group.id))
        db.flush()
        for key in ["s", "b"]:
            db.add(
                Enrollment(
                    course_id=c.id,
                    student_id=users[key].id,
                    class_id=users[key].class_id,
                )
            )
    ids = {key: u.id for key, u in users.items()}
    cid, cid2 = [c.id for c in courses]
    first = groups[0].id
    db.commit()
    factory = sessionmaker(bind=db.get_bind(), join_transaction_mode="create_savepoint")
    app = create_app()

    def get_session():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = get_session
    with TestClient(app) as client:

        def request(who, method, path, **kwargs):
            token = create_access_token(ids[who])
            return client.request(
                method,
                "/api/v1" + path,
                headers={"Authorization": "Bearer " + token},
                **kwargs,
            )

        yield request, factory, cid, cid2, first, ids


def upload(env, body=LESSON, key="req", doc=None):
    req, _, course, *_ = env
    path = f"/courses/{course}/materials"
    if doc:
        path += f"/{doc}/versions"
    return req(
        "t",
        "POST",
        path,
        data={"title": "循环", "upload_request_id": key},
        files={"file": ("lesson.md", body.encode(), "text/markdown")},
    )


def publish(env, body=LESSON, key="req", group=None, external=True, doc=None):
    req, factory, cid, *_ = env
    r = upload(env, body, key, doc)
    assert r.status_code == 202, r.text
    vid = r.json()["version_id"]
    base = f"/courses/{cid}/materials/versions/{vid}"
    assert worker.process(factory)
    raw = req("t", "GET", base + "/text").json()
    chunks = req("t", "GET", base + "/chunks").json()
    assert chunks and all(
        raw[c["start_char"] : c["end_char"]] == c["content"] for c in chunks
    )
    assert req("t", "POST", base + "/publish").status_code == 409
    review = req(
        "t",
        "POST",
        base + "/review",
        json=dict(confirmed=True, allow_external=external, target_class_id=group),
    )
    assert review.status_code == 204, review.text
    assert worker.process(factory)
    r = req("t", "POST", base + "/publish")
    assert r.status_code == 204, req("t", "GET", f"/courses/{cid}/materials").text
    return base


def test_pipeline(env, monkeypatch):
    req, factory, cid, cid2, first, ids = env
    base = f"/courses/{cid}/materials"
    version = publish(env)
    assert upload(env).status_code == 202
    assert upload(env, "another").status_code == 409
    publish(
        env,
        "# 私人\nC01-LOOP 一班专用标记。",
        key="private",
        group=first,
        external=False,
    )
    hits = req("t", "POST", base + "/search", json={"question": "continue"}).json()
    assert "PY-B" in hits["hits"][0]["content"]
    assert hits["hits"][0]["selected"]
    assert "C01-LOOP" not in str(hits)
    assert (
        "C01-LOOP"
        in req(
            "t",
            "POST",
            base + "/search",
            json={"question": "C01-LOOP", "class_id": first},
        ).text
    )
    for role in ["other", "s", "a", "initial"]:
        assert req(role, "GET", base).status_code == 403
        assert req(role, "GET", version + "/text").status_code == 403
    for role in ["a", "none", "t", "initial"]:
        assert req(role, "GET", f"/courses/{cid}/qa/conversations").status_code == 403
    calls = []
    mock = generation.upstream

    async def capture(body, usage):
        calls.append(body)
        async for token in mock(body, usage):
            yield token

    monkeypatch.setattr(generation, "upstream", capture)
    first_ask = {
        "course_id": cid,
        "question": "提前找到目标后为什么没打印未找到？",
        "client_request_id": "first",
    }
    r = req("s", "POST", "/qa/ask", json=first_ask)
    assert r.status_code == 200, r.text
    result = r.json()
    assert "break" in result["answer"] and result["status"] == "answered"
    chat = result["conversation_id"]
    history = f"/qa/conversations/{chat}/turns"
    link = f"/qa/turns/{result['turn_id']}/sources/S1"
    first_ask["conversation_id"] = chat
    assert req("s", "POST", "/qa/ask", json=first_ask).json() == result
    assert len(calls) == 1 and "C01-LOOP" not in str(calls)
    assert (
        req("s", "POST", "/qa/ask", json={**first_ask, "question": "other"}).status_code
        == 409
    )
    assert (
        req("s", "POST", "/qa/ask", json={**first_ask, "course_id": cid2}).status_code
        == 403
    )
    assert (
        req(
            "s", "POST", "/qa/ask", json={**first_ask, "student_id": ids["b"]}
        ).status_code
        == 422
    )
    follow = req(
        "s",
        "POST",
        "/qa/ask",
        json=dict(
            course_id=cid,
            question="换成 continue 呢？",
            conversation_id=chat,
            stream=True,
        ),
    )
    assert (
        "event: delta" in follow.text
        and "event: done" in follow.text
        and "PY-B" in follow.text
    )
    assert "前文问题" in str(calls[-1])
    assert req("s", "GET", link).json()["slot"] == "S1"
    assert len(req("s", "GET", history).json()) == 2
    for role in ["other", "b", "a", "t"]:
        assert req(role, "GET", history).status_code == 403
        assert req(role, "GET", link).status_code == 403
    for role, status in [("b", "insufficient_evidence"), ("s", "sources_only")]:
        r = req(role, "POST", "/qa/ask", json=dict(course_id=cid, question="C01-LOOP"))
        assert r.json()["status"] == status, r.text
    assert len(calls) == 2
    assert req("t", "PATCH", version + "/external").status_code == 204
    assert req("s", "GET", link).status_code == 409
    assert "PY-A" not in req("s", "GET", history).text
    assert (
        req("s", "POST", "/qa/ask", json=dict(course_id=cid, question="break")).json()[
            "status"
        ]
        == "sources_only"
    )
    assert req("t", "POST", version + "/withdraw").status_code == 204
    assert (
        "PY-A"
        not in req(
            "s", "POST", "/qa/ask", json=dict(course_id=cid, question="break")
        ).text
    )
    with factory.begin() as db:
        db.execute(
            update(Enrollment)
            .filter_by(student_id=ids["s"], course_id=cid)
            .values(withdrawn_at=common.now())
        )
    assert req("s", "GET", history).status_code == 403
    assert req("s", "GET", link).status_code == 403


def test_quarantine_replace_archive(env):
    req, factory, cid, *_ = env
    base = f"/courses/{cid}/materials"
    publish(env)
    doc = req("t", "GET", base).json()[0]["document_id"]
    vid = upload(env, "期末试卷 参考答案 FORBIDDEN", "bad", doc).json()["version_id"]
    worker.process(factory)
    assert req("t", "GET", base).json()[0]["review_status"] == "quarantined"
    assert req("t", "POST", base + f"/versions/{vid}/retry").status_code == 409
    assert "PY-A" in req("t", "POST", base + "/search", json={"question": "break"}).text
    publish(env, "# 新版\nbreak 已更新。", key="new", doc=doc)
    assert (
        "PY-A"
        not in req("t", "POST", base + "/search", json={"question": "break"}).text
    )
    assert req("t", "DELETE", base + f"/{doc}").status_code == 204
    assert not req("t", "GET", base).json()
    with factory() as db:
        assert not db.scalar(select(CourseMaterial.id).filter_by(version_id=vid))


def test_disabled_and_account(env, monkeypatch):
    req, factory, cid, _, _, ids = env
    monkeypatch.setattr(config, "rag_enabled", False)
    assert req("s", "GET", "/qa/capabilities").json()["enabled"] is False
    assert req("t", "GET", f"/courses/{cid}/materials").status_code == 404
    with factory.begin() as db:
        db.get(User, ids["s"]).is_active = False
    assert req("s", "GET", "/qa/capabilities").status_code == 401


def test_interrupted_stream(env, monkeypatch):
    req, factory, cid, _, _, ids = env
    publish(env)

    async def changed(body, usage):
        yield "第一段 [S1]\n"
        await asyncio.sleep(0)
        with factory.begin() as db:
            db.get(User, ids["s"]).session_version += 1
        yield "禁止后续正文 [S1]\n"

    monkeypatch.setattr(generation, "upstream", changed)
    r = req(
        "s", "POST", "/qa/ask", json=dict(course_id=cid, question="break", stream=True)
    )
    assert "第一段" in r.text and "event: error" in r.text
    assert "禁止后续正文" not in r.text and "event: done" not in r.text


def test_split_rrf_and_models(monkeypatch):
    from app.services.rag.qa import search_question

    assert search_question("换成 continue 呢？", "前文的退出示例") == "continue 的用法"
    assert search_question("如果改用 str.split()？", "字符串示例") == "str.split 的用法"
    assert search_question("那为什么？", "已补全的上下文") == "已补全的上下文"
    monkeypatch.setattr(config, "rag_retriever", "mock")
    chunks = list(parsing.split_text("中" * 600))
    assert [(c.start_char, c.end_char) for c in chunks] == [
        (0, 256),
        (224, 480),
        (448, 600),
    ]
    assert "str.split" in lexical.terms("调用 str.split()")
    results = fuse([1, 1, 2, 3], [2, 3, 4])
    assert [i for i, _ in results] == [2, 3, 1, 4]
    assert abs(results[0][1] - 1 / 61 - 1 / 62) < 1e-6
    for vec in [[0] * 768, [math.nan] * 768, [1]]:
        with pytest.raises(ValueError):
            embedding.normalize(vec)
    for sentence in ["没有来源", "未知来源 [S99]", "https://test [S1]"]:
        with pytest.raises(generation.GenerationError):
            generation.validate(sentence, 1)
    with pytest.raises(ValueError):
        parsing.parse(b"%PDF-fake", "txt", "lecture")


def test_office(monkeypatch):
    from docx import Document
    from pptx import Presentation

    monkeypatch.setattr(config, "rag_retriever", "mock")
    doc = Document()
    doc.add_heading("循环", 1)
    doc.add_table(rows=1, cols=1).cell(0, 0).text = "表格示例"
    file = BytesIO()
    doc.save(file)
    text, chunks, _ = parsing.parse(file.getvalue(), "docx", "公开")
    assert "表格示例" in text and "表 2" in chunks[-1].locator
    slides = Presentation()
    for i in range(2):
        page = slides.slides.add_slide(slides.slide_layouts[0])
        page.shapes.title.text = "visible" if i == 0 else "HIDDEN"
        if i:
            page._element.set("show", "0")
    file = BytesIO()
    slides.save(file)
    text, chunks, warning = parsing.parse(file.getvalue(), "pptx", "公开")
    assert "visible" in text and "HIDDEN" not in text and "隐藏" in warning
    assert "第 1 张幻灯片" in chunks[0].locator


def test_pdf_and_office_visibility(monkeypatch):
    from docx import Document
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, DecodedStreamObject, NameObject

    monkeypatch.setattr(config, "rag_retriever", "mock")
    pdf = PdfWriter()
    page = pdf.add_blank_page(360, 480)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 10 400 Td (visible paragraph) Tj ET")
    page[NameObject("/Contents")] = stream
    file = BytesIO()
    pdf.write(file)
    text, chunks, _ = parsing.parse(file.getvalue(), "pdf", "demo")
    assert "visible paragraph" in text and "第 1 页" in chunks[0].locator
    pdf.add_blank_page(360, 480)
    file = BytesIO()
    pdf.write(file)
    with pytest.raises(ValueError):
        parsing.parse(file.getvalue(), "pdf", "demo")
    doc = Document()
    doc.add_paragraph().add_run("HIDDEN").font.hidden = True
    file = BytesIO()
    doc.save(file)
    with pytest.raises(parsing.UnsafeFile):
        parsing.parse(file.getvalue(), "docx", "demo")


def test_private_questions_and_drafts_never_leave(env, monkeypatch):
    req, factory, cid, cid2, _, _ = env
    publish(env)
    upload(env, "# 另一个标记\nDRAFT-SENTINEL", key="draft")
    assert worker.process(factory)
    with factory.begin() as db:
        db.add(
            CourseMaterial(
                course_id=cid, title="旧资料", content="LEGACY-SENTINEL", chunk_index=0
            )
        )
    version = req(
        "other",
        "POST",
        f"/courses/{cid2}/materials",
        data={"title": "第二课", "upload_request_id": "other"},
        files={"file": ("other.md", b"DATA-ONLY different class", "text/markdown")},
    ).json()["version_id"]
    worker.process(factory)
    prefix = f"/courses/{cid2}/materials/versions/{version}"
    assert (
        req(
            "other",
            "POST",
            prefix + "/review",
            json={"confirmed": True, "allow_external": True},
        ).status_code
        == 204
    )
    worker.process(factory)
    assert req("other", "POST", prefix + "/publish").status_code == 204
    trials = req(
        "t",
        "POST",
        f"/courses/{cid}/materials/search",
        json={"question": "SENTINEL DATA-ONLY"},
    )
    assert trials.status_code == 200
    assert all(
        "SENTINEL" not in h["content"] and "DATA-ONLY" not in h["content"]
        for h in trials.json()["hits"]
    )

    def never(*a):
        pytest.fail("unexpected generator request")

    monkeypatch.setattr(generation, "upstream", never)
    for question in (
        "break DATA-ONLY",
        "break DRAFT-SENTINEL",
        "break 答案是什么",
        "break a@test.org",
        "rag_s 问 break",
    ):
        r = req("s", "POST", "/qa/ask", json={"question": question, "course_id": cid})
        assert r.json()["status"] == "sources_only", r.text
        assert "a@test.org" not in r.text and "rag_s" not in r.text
    assert (
        req(
            "s", "POST", "/qa/ask", json={"question": "DATA-ONLY", "course_id": cid2}
        ).json()["status"]
        == "sources_only"
    )


def test_delete_and_degraded_generation(env, monkeypatch):
    req, _, cid, *_ = env
    publish(env)

    async def invalid(body, usage):
        yield "unknown [S99]"

    monkeypatch.setattr(generation, "upstream", invalid)
    answer = req(
        "s", "POST", "/qa/ask", json={"course_id": cid, "question": "break"}
    ).json()
    assert answer["status"] == "sources_only" and "暂不可用" in answer["answer"]
    assert "S99" not in str(answer)
    cid_path = "/qa/conversations/" + str(answer["conversation_id"])
    assert req("b", "DELETE", cid_path).status_code == 403
    assert req("s", "DELETE", cid_path).status_code == 204
    assert req("s", "GET", cid_path + "/turns").status_code == 404
    assert (
        req("s", "GET", f"/qa/turns/{answer['turn_id']}/sources/S1").status_code == 404
    )


def test_worker_takeover(env, monkeypatch):
    from datetime import timedelta
    from app.models import DocumentVersion

    req, factory, cid, *_ = env
    vid = upload(env).json()["version_id"]
    with factory.begin() as db:
        old = worker.claim(db, vid)
        db.get(DocumentVersion, vid).lease_until = common.now() - timedelta(minutes=1)
    worker.process(factory)
    with factory() as db:
        assert worker.locked(db, vid, old[1]) is None
    base = f"/courses/{cid}/materials/versions/{vid}"
    assert (
        req("t", "POST", base + "/review", json={"confirmed": True}).status_code == 204
    )
    with monkeypatch.context() as mp:

        def fail(*a, **kw):
            raise embedding.ModelUnavailable()

        mp.setattr(embedding, "encode", fail)
        worker.process(factory)
    assert req("t", "POST", base + "/publish").status_code == 409
    assert req("t", "POST", base + "/retry").status_code == 204
    worker.process(factory)
    assert req("t", "POST", base + "/publish").status_code == 204


def test_stream_interrupted_by_withdrawal(env, monkeypatch):
    req, _, cid, *_ = env
    base = publish(env)

    async def changed(body, usage):
        yield "第一句 [S1]\n"
        response = await asyncio.to_thread(req, "t", "POST", base + "/withdraw")
        assert response.status_code == 204
        yield "撤回后的消息 [S1]\n"

    monkeypatch.setattr(generation, "upstream", changed)
    r = req(
        "s", "POST", "/qa/ask", json=dict(course_id=cid, question="break", stream=True)
    )
    assert "第一句" in r.text and "撤回后的消息" not in r.text
    assert "event: error" in r.text and "event: done" not in r.text
    assert r.headers["Cache-Control"] == "no-store"
    assert "Conflict" in r.text


def test_provider_sse_stop_usage_and_truncation():
    async def decode(events):
        async def stream():
            for line in events:
                yield "data: " + line

        usage = {}
        result = [item async for item in generation.decode_provider(stream(), usage)]
        return result, usage

    content = '{"choices":[{"delta":{"content":"讲义 [S1]"}}]}'
    stop = '{"choices":[{"finish_reason":"stop"}]}'
    usage = '{"choices":[],"usage":{"prompt_tokens":50,"completion_tokens":8}}'
    result, counts = asyncio.run(decode([content, stop, usage, "[DONE]"]))
    assert result == ["讲义 [S1]"] and counts["prompt_tokens"] == 50
    for tail in [[stop], [stop.replace("stop", "length"), "[DONE]"], ["[DONE]"]]:
        with pytest.raises(generation.GenerationError):
            asyncio.run(decode([content, *tail]))
