"""Install only synthetic teaching texts in the demo database."""

import argparse
from time import monotonic, sleep
from io import BytesIO

from fastapi import UploadFile
from sqlalchemy import select, text

from app.core.config import DEMO_DATABASE, Settings
from app.db.session import SessionLocal
from app.models import Class, Course, User, DocumentVersion
from app.schemas.materials import Review
from app.services.rag import config, materials, worker
from scripts.demo_data import MAIN, CONTROL

LESSON = """# 提前退出循环 · PY-A
找到目标时，break 提前退出当前循环，此时循环的 else 不执行，所以不会打印「未找到」。

# 跳过本轮 · PY-B
continue 只跳过本轮余下语句，不会提前结束循环。如果循环正常耗尽，仍会执行 else。

# 字符串处理 · PY-D
用 str.split 可以按分隔符把字符串拆分成列表。"""
EXTRA = """# 一班练习
C01-LOOP 是本班的练习标记。"""
DATA = """# 缺失数据
DATA-ONLY 标记缺失数据处理的示例。"""
SAMPLES = [
    ("teacher1", MAIN, "循环控制", LESSON, None, True),
    ("teacher1", MAIN, "一班练习", EXTRA, "C01", False),
    ("teacher2", CONTROL, "数据清洗", DATA, None, False),
]


def wait_for(factory, vid, target):
    # The running web service might already have leased this same demo upload.
    deadline = monotonic() + 300
    while monotonic() < deadline:
        worker.process(factory, vid)
        with factory() as db:
            row = db.get(DocumentVersion, vid)
            if row.stage == target:
                return
            if row.stage == "failed":
                raise SystemExit(row.error_code)
        sleep(0.3)
    raise SystemExit("等待示例讲义处理超时，请检查教师知识库")


def seed(factory=SessionLocal):
    added = 0
    for i, (name, course, title, body, group, external) in enumerate(SAMPLES):
        request = f"seed-rag-lesson-v1-{config.rag_retriever}-{i}"
        with factory() as db:
            teacher = db.scalar(select(User).filter_by(username=name, role="teacher"))
            if not teacher:
                raise SystemExit("请先执行 python -m scripts.seed --demo")
            uid = teacher.id
            cid = db.scalars(
                select(Course.id).filter_by(teacher_id=uid, name=course)
            ).one()
            gid = (
                db.scalars(select(Class.id).filter_by(code=group)).one()
                if group
                else None
            )
            if db.scalar(
                select(DocumentVersion.id).filter_by(
                    course_id=cid, uploaded_by=uid, upload_request_id=request
                )
            ):
                continue
            file = UploadFile(BytesIO(body.encode()), filename=title + ".md")
            vid = materials.upload(db, teacher, cid, file, title, request)
            wait_for(factory, vid, "chunked")
            materials.change(
                db,
                db.get(User, uid),
                cid,
                vid,
                "review",
                Review(confirmed=True, target_class_id=gid, allow_external=external),
            )
            wait_for(factory, vid, "ready")
            materials.change(db, db.get(User, uid), cid, vid, "publish")
            added += 1
    return added


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", required=True)
    parser.parse_args()
    settings = Settings()
    if (
        not config.rag_enabled
        or settings.app_env != "development"
        or settings.sqlalchemy_url.database != DEMO_DATABASE
    ):
        raise SystemExit("Requires RAG_ENABLED and exam_demo")
    with SessionLocal() as db:
        if db.scalar(text("SELECT current_database()")) != DEMO_DATABASE:
            raise SystemExit("Unexpected target")
    print("Added", seed(), "course documents")


if __name__ == "__main__":
    main()
