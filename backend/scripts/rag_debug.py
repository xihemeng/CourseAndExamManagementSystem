"""Inspect only synthetic data. No remote generation or persistent lab tables."""

import argparse
import asyncio
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4


def vectors(engine, full):
    from app.services.rag import embedding
    from scripts.seed_rag import LESSON, DATA

    with engine.connect() as conn:
        conn.exec_driver_sql(
            "CREATE TEMP TABLE lab_vec(id int PRIMARY KEY,v vector(3)) ON COMMIT DROP"
        )
        conn.exec_driver_sql("""INSERT INTO lab_vec VALUES
          (1,'[1,0,0]'),(2,'[2,0,0]'),(3,'[0,1,0]'),(4,'[-1,0,0]')""")
        rows = conn.exec_driver_sql("""SELECT id,vector_dims(v),pg_column_size(v),-(v <#> '[1,0,0]'),
                1-(v <=> '[1,0,0]'),v <-> '[1,0,0]' FROM lab_vec ORDER BY id""")
        for row, expected in zip(
            rows, [(1, 1, 0), (2, 1, 1), (0, 0, math.sqrt(2)), (-1, -1, 2)], strict=True
        ):
            print(*row)
            if not all(
                abs(x - y) < 1e-5 for x, y in zip(row[3:], expected, strict=True)
            ):
                raise SystemExit("distance mismatch")
        conn.rollback()
    question = "提前找到目标后，为什么没打印未找到？"
    start = perf_counter()
    docs = embedding.encode([*LESSON.split("\n\n"), DATA])
    q = embedding.encode([question], query=True)[0]
    q2 = embedding.encode([question], query=True)[0]
    print(
        embedding.profile(),
        "seconds",
        round(perf_counter() - start, 3),
        "repeat",
        sum(a * b for a, b in zip(q, q2)),
    )
    for v in [*docs, q]:
        print(
            "dim",
            len(v),
            "norm",
            math.hypot(*v),
            "score",
            round(sum(a * b for a, b in zip(q, v)), 4),
            v if full else v[:8],
        )


def trace(engine, verbose):
    from sqlalchemy import select
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.schema import CreateSchema, DropSchema
    from app.core.security import create_access_token
    from app.db.base import Base
    from app.models import Class, Course, CourseClass, Enrollment, User
    from app.schemas.qa import Ask
    from app.services import attachments
    from app.services.rag import qa
    from scripts.seed_rag import seed, MAIN, CONTROL

    name = "rag_lab_" + uuid4().hex
    isolated = engine.execution_options(schema_translate_map={None: name})
    factory = sessionmaker(bind=isolated)
    with isolated.begin() as conn:
        conn.execute(CreateSchema(name))
        Base.metadata.create_all(conn)
    previous = attachments.UPLOADS
    try:
        with TemporaryDirectory() as tmp:
            attachments.UPLOADS = Path(tmp)
            with factory.begin() as db:
                group = Class(code="C01", name="一班")
                db.add(group)
                db.flush()
                student = User(
                    name="合成学生",
                    username="sample",
                    role="student",
                    class_id=group.id,
                    password_hash="unused",
                )
                db.add(student)
                for i, course in enumerate((MAIN, CONTROL), 1):
                    teacher = User(
                        name="合成教师",
                        username=f"teacher{i}",
                        role="teacher",
                        password_hash="unused",
                    )
                    db.add(teacher)
                    db.flush()
                    c = Course(name=course, teacher_id=teacher.id)
                    db.add(c)
                    db.flush()
                    db.add(CourseClass(course_id=c.id, class_id=group.id))
                    db.flush()
                    db.add(
                        Enrollment(
                            course_id=c.id, student_id=student.id, class_id=group.id
                        )
                    )
                uid = student.id
                cid = db.scalar(select(Course.id).where(Course.name == MAIN))
            seed(factory)

            async def run():
                chat = None
                for question in (
                    "为什么提前退出循环后没有打印未找到？",
                    "换成 continue 呢？",
                    "量子引力的实验进展",
                ):
                    with factory() as db:
                        job = qa.begin(
                            db,
                            uid,
                            create_access_token(uid),
                            Ask(course_id=cid, conversation_id=chat, question=question),
                        )
                    chat = job.chat
                    print(job.request, job.query)
                    print("retrieval", qa.search_question(job.question, job.query))
                    async for event, data in qa.events(job):
                        if event == "error":
                            raise RuntimeError(data["message"])
                        if event == "done":
                            print(
                                data["status"],
                                [c["locator"] for c in data["citations"]],
                            )
                            if verbose:
                                print(data["answer"])

            asyncio.run(run())
    finally:
        attachments.UPLOADS = previous
        with isolated.begin() as conn:
            conn.execute(DropSchema(name, cascade=True))


def main():
    os.environ.update(
        APP_ENV="test", RAG_LLM_MODE="mock", RAG_ALLOW_EXTERNAL="false", LLM_API_KEY=""
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("vectors", "trace"))
    parser.add_argument("--case", choices=("py-break",), default="py-break")
    parser.add_argument("--full-vector", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    from app.core.config import Settings
    from app.db.session import engine
    from app.services.rag import config, retrieval, generation

    if (
        engine.url != Settings(app_env="test").sqlalchemy_url
        or engine.url.database != "exam_test"
        or config.rag_llm_mode != "mock"
        or config.rag_allow_external
    ):
        raise SystemExit("Only offline exam_test is supported")
    with engine.connect() as conn:
        if (
            conn.exec_driver_sql("SELECT current_database()").scalar_one()
            != "exam_test"
        ):
            raise SystemExit("Unexpected database")
    if args.action == "vectors":
        vectors(engine, args.full_vector)
        return

    from unittest.mock import patch

    search, upstream = retrieval.search, generation.upstream

    def record(*a, **kw):
        start = perf_counter()
        result = search(*a, **kw)
        print(
            "search ms",
            round((perf_counter() - start) * 1000),
            result.terms,
            result.warning or "",
        )
        for h in result.hits:
            print(
                h.chunk_id,
                h.locator,
                h.semantic_rank,
                h.keyword_rank,
                round(h.rrf, 6),
                h.logit,
                h.reason,
            )
        return result

    async def capture(body, usage):
        if args.verbose:
            print(body["messages"])
        async for line in upstream(body, usage):
            yield line

    with (
        patch.object(retrieval, "search", record),
        patch.object(generation, "upstream", capture),
    ):
        trace(engine, args.verbose)


if __name__ == "__main__":
    main()
