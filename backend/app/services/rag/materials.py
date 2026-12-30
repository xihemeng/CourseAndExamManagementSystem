"""Course ownership, immutable originals and transactional publication."""

import hashlib
from pathlib import Path
from uuid import uuid4

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.core.errors import Conflict, Forbidden, InvalidInput, NotFound
from app.models import (
    CourseMaterial as Chunk,
    CourseState,
    Document,
    DocumentVersion as Version,
)
from app.services import attachments, common, courses
from app.services.rag import embedding, lexical, parsing
from app.schemas.materials import VersionInfo


def original(key):
    if len(key) != 32 or any(c not in "0123456789abcdef" for c in key):
        raise NotFound("原件不存在")
    return attachments.UPLOADS / "rag" / key


def read_verified(key, digest):
    path = original(key)
    if (
        path.is_symlink()
        or not path.is_file()
        or path.stat().st_size > parsing.MAX_BYTES
    ):
        raise Conflict("讲义原件缺失，请重新上传")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise Conflict("原件内容已改变，请重新上传")
    return data


def document(db, course, doc_id, *, lock=False):
    doc = db.get(Document, doc_id, with_for_update=lock)
    if not doc or doc.archived_at:
        raise NotFound("资料不存在或已归档")
    if doc.course_id != course:
        raise Forbidden("资料不属于此课程")
    return doc


def version(db, course, vid, *, lock=False):
    row = db.get(Version, vid, with_for_update=lock)
    if not row:
        raise NotFound("版本不存在")
    if row.course_id != course:
        raise Forbidden("版本不属于此课程")
    document(db, course, row.document_id)
    return row


def versions(db, course):
    rows = db.scalars(
        select(Version)
        .join(Document)
        .where(Version.course_id == course, Document.archived_at.is_(None))
        .order_by(Version.id.desc())
    )
    return [VersionInfo.model_validate(row) for row in rows]


def upload(db, teacher, course, file, title, request_id, doc_id=None):
    filename = attachments.safe_name(file.filename)
    kind = Path(filename or "").suffix[1:].lower()
    title = title.strip()
    if (
        not filename
        or kind not in parsing.TYPES
        or not title
        or "\0" in title
        or len(title) > 200
    ):
        raise InvalidInput("请填写标题并选择 MD、TXT、文字版 PDF、DOCX 或 PPTX")
    courses.owned_course(db, teacher, course)
    uid = teacher.id
    key = uuid4().hex
    path = original(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    keep = False
    try:
        digest = hashlib.sha256()
        with path.open("xb") as out:
            while buf := file.file.read(128 * 1024):
                if out.tell() + len(buf) > parsing.MAX_BYTES:
                    raise InvalidInput("资料不能超过 20 MiB")
                digest.update(buf)
                out.write(buf)
            if not out.tell():
                raise InvalidInput("不能上传空文件")
        with common.transaction(db):
            courses.owned_course(db, teacher, course, lock=True)
            old = db.scalar(
                select(Version).filter_by(
                    course_id=course, uploaded_by=uid, upload_request_id=request_id
                )
            )
            if old:
                if (
                    old.source_hash,
                    old.title,
                    old.file_name,
                    old.document_id if old.version_no > 1 else None,
                ) != (digest.hexdigest(), title, filename, doc_id):
                    raise Conflict("重复使用了上传请求号")
                return old.id
            if doc_id is None:
                doc = Document(course_id=course, created_by=uid)
                db.add(doc)
                db.flush()
                doc_id = doc.id
                number = 1
            else:
                document(db, course, doc_id, lock=True)
                number = (
                    db.scalar(
                        select(func.max(Version.version_no)).filter_by(
                            document_id=doc_id
                        )
                    )
                    + 1
                )
            row = Version(
                document_id=doc_id,
                course_id=course,
                version_no=number,
                uploaded_by=uid,
                upload_request_id=request_id,
                title=title,
                file_type=kind,
                file_name=filename,
                storage_key=key,
                source_hash=digest.hexdigest(),
                parser_version="visible-v1",
                chunk_profile=embedding.profile() + "-256-384-32",
            )
            db.add(row)
            db.flush()
            vid = row.id
        keep = True
        return vid
    finally:
        if not keep:
            path.unlink(missing_ok=True)


def bump(db, course):
    db.execute(
        insert(CourseState)
        .values(course_id=course, revision=1)
        .on_conflict_do_update(
            index_elements=[CourseState.course_id],
            set_={"revision": CourseState.revision + 1},
        )
    )


def change(db, teacher, course, vid, action, review=None):
    with common.transaction(db):
        courses.owned_course(db, teacher, course, lock=True)
        row = version(db, course, vid, lock=True)
        if (
            action == "retry"
            and row.stage == "failed"
            and row.review_status != "quarantined"
        ):
            row.error_code = None
            row.stage = "chunked" if row.chunk_count else "queued"
            row.attempt_count = 0
        elif (
            action == "review"
            and row.stage == "chunked"
            and row.review_status == "pending"
        ):
            if not review.confirmed:
                raise InvalidInput("请先核对原文及分块，确认教学用途")
            courses.check_class(db, course, review.target_class_id)
            row.review_status = "approved"
            row.reviewed_at = common.now()
            row.reviewed_by = teacher.id
            row.target_class_id = review.target_class_id
            row.allow_external = review.allow_external
        elif (
            action == "publish"
            and row.stage == "ready"
            and row.visibility == "draft"
            and row.review_status == "approved"
        ):
            read_verified(row.storage_key, row.source_hash)
            courses.check_class(db, course, row.target_class_id)
            count = db.scalar(
                select(func.count())
                .select_from(Chunk)
                .where(
                    Chunk.version_id == vid,
                    Chunk.embedding.is_not(None),
                    Chunk.search_vector.is_not(None),
                    Chunk.embedding_profile == embedding.profile(),
                    Chunk.lexical_profile == lexical.PROFILE,
                )
            )
            if not count or count != row.chunk_count:
                raise Conflict("索引不完整或模型已更换，请重新上传")
            db.execute(
                update(Version)
                .where(
                    Version.document_id == row.document_id,
                    Version.visibility == "published",
                )
                .values(visibility="retired")
            )
            row.visibility = "published"
            row.published_at = common.now()
            bump(db, course)
        elif action == "withdraw" and row.visibility == "published":
            row.visibility = "retired"
            bump(db, course)
        elif action == "external" and row.allow_external:
            row.allow_external = False
            bump(db, course)
        else:
            raise Conflict("版本状态已变化，请刷新后重试")


def archive(db, teacher, course, doc_id):
    with common.transaction(db):
        courses.owned_course(db, teacher, course, lock=True)
        doc = document(db, course, doc_id, lock=True)
        doc.archived_at = common.now()
        db.execute(
            update(Version)
            .filter_by(document_id=doc_id)
            .values(visibility="retired", lease_token=None, lease_until=None)
        )
        bump(db, course)
