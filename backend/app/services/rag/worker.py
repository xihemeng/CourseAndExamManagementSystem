"""A single local worker, with renewable database leases across restarts."""

import hashlib
import logging
from dataclasses import asdict
from datetime import timedelta
from threading import Event, Thread
from uuid import uuid4

from sqlalchemy import and_, func, or_, select, update, delete

from app.db.session import SessionLocal
from app.models import (
    CourseMaterial as Chunk,
    Document,
    DocumentVersion as Version,
    Turn,
    TurnSource,
    Conversation,
)
from app.services.common import now
from app.services.rag import config, embedding, lexical, parsing, materials

log = logging.getLogger(__name__)
LEASE = timedelta(minutes=5)


def claim(db, vid=None):
    ready = or_(
        Version.stage == "queued",
        and_(Version.stage == "chunked", Version.review_status == "approved"),
        and_(
            Version.stage.in_(["processing", "indexing"]), Version.lease_until < now()
        ),
    )
    query = (
        select(Version)
        .join(Document)
        .where(
            ready,
            Document.archived_at.is_(None),
            Version.visibility == "draft",
            Version.review_status != "quarantined",
        )
    )
    if vid:
        query = query.where(Version.id == vid)
    row = db.scalar(
        query.order_by(Version.id)
        .with_for_update(of=Version, skip_locked=True)
        .limit(1)
    )
    if row is None:
        return
    row.attempt_count += 1
    if row.attempt_count > 5:
        row.stage, row.error_code = "failed", "多次处理中断，请重试"
        return
    row.lease_token = uuid4().hex
    row.lease_until = now() + LEASE
    row.stage = "indexing" if row.review_status == "approved" else "processing"
    return (
        row.id,
        row.lease_token,
        row.stage,
        row.storage_key,
        row.source_hash,
        row.file_type,
        row.title,
        row.file_name,
        row.chunk_profile,
    )


def locked(db, vid, token):
    return db.scalar(
        select(Version)
        .filter_by(id=vid, lease_token=token, visibility="draft")
        .with_for_update()
    )


def finish(row, stage, error=None):
    row.stage = stage
    row.lease_token = row.lease_until = None
    row.error_code = error


def index(factory, vid, token):
    while True:
        with factory.begin() as db:
            row = locked(db, vid, token)
            if not row:
                return
            pending = db.execute(
                select(Chunk.id, Chunk.content, Chunk.locator)
                .where(
                    Chunk.version_id == vid,
                    or_(
                        Chunk.embedding.is_(None),
                        Chunk.search_vector.is_(None),
                        Chunk.embedding_profile.is_distinct_from(embedding.profile()),
                        Chunk.lexical_profile.is_distinct_from(lexical.PROFILE),
                    ),
                )
                .order_by(Chunk.chunk_index)
                .limit(4)
            ).all()
            if not pending:
                if not row.chunk_count or row.indexed_count != row.chunk_count:
                    raise ValueError()
                finish(row, "ready")
                return
            row.lease_until = now() + LEASE
        vectors = embedding.encode([f"{loc[:64]}\n{body}" for _, body, loc in pending])
        words = [" ".join(lexical.terms(body)) for _, body, _ in pending]
        with factory.begin() as db:
            row = locked(db, vid, token)
            if not row:
                return
            for (cid, _, _), vec, keywords in zip(pending, vectors, words, strict=True):
                db.execute(
                    update(Chunk)
                    .where(Chunk.id == cid)
                    .values(
                        embedding=vec,
                        embedding_profile=embedding.profile(),
                        lexical_profile=lexical.PROFILE,
                        search_vector=func.to_tsvector("simple", keywords),
                    )
                )
            row.indexed_count += len(pending)


def process(factory=SessionLocal, vid=None):
    with factory.begin() as db:
        job = claim(db, vid)
    if not job:
        return False
    vid, token, stage, key, digest, kind, title, filename, profile = job
    try:
        if profile != embedding.profile() + "-256-384-32":
            raise embedding.ModelUnavailable()
        raw = materials.read_verified(key, digest)
        if stage == "indexing":
            index(factory, vid, token)
        else:
            text, chunks, warning = parsing.parse(raw, kind, title + " " + filename)
            with factory.begin() as db:
                row = locked(db, vid, token)
                if not row:
                    return True
                row.normalized_text = text
                row.warning = warning
                row.chunk_count = len(chunks)
                for i, part in enumerate(chunks):
                    db.add(
                        Chunk(
                            version_id=vid,
                            course_id=row.course_id,
                            title=title,
                            source_file=filename,
                            chunk_index=i,
                            **asdict(part),
                            content_hash=hashlib.sha256(
                                part.content.encode()
                            ).hexdigest(),
                        )
                    )
                finish(row, "chunked")
    except Exception as exc:
        log.warning("RAG document processing failed: %s", type(exc).__name__)
        with factory.begin() as db:
            row = locked(db, vid, token)
            if row:
                if isinstance(exc, parsing.UnsafeFile):
                    row.review_status = "quarantined"
                    message = "疑似敏感资料、外链或隐藏内容，已隔离。请检查后重新上传"
                elif isinstance(exc, embedding.ModelUnavailable):
                    message = "本地模型未就绪或版本不符，请检查模型配置"
                elif stage == "indexing":
                    message = "索引失败，请检查模型与数据库后重试"
                else:
                    message = "无法解析，请检查格式、页数、文字层或 UTF-8 编码"
                finish(row, "failed", message)
    return True


def cleanup(db):
    db.execute(
        update(Turn)
        .where(
            Turn.status.in_(("pending", "streaming")),
            Turn.created_at < now() - timedelta(minutes=10),
        )
        .values(status="failed", finished_at=now())
    )
    old = select(Conversation.id).where(
        Conversation.deleted_at < now() - timedelta(days=config.rag_retention_days)
    )
    db.execute(
        delete(TurnSource).where(
            TurnSource.turn_id.in_(select(Turn.id).where(Turn.conversation_id.in_(old)))
        )
    )
    db.execute(delete(Turn).where(Turn.conversation_id.in_(old)))
    db.execute(delete(Conversation).where(Conversation.id.in_(old)))


def start():
    stop = Event()

    def run():
        next_clean = now()
        while not stop.is_set():
            try:
                if now() >= next_clean:
                    with SessionLocal.begin() as db:
                        cleanup(db)
                    next_clean = now() + timedelta(minutes=1)
                if not process():
                    stop.wait(1)
            except Exception as exc:
                log.warning("RAG worker unavailable: %s", type(exc).__name__)
                stop.wait(5)

    thread = Thread(target=run, daemon=True, name="rag-index")
    thread.start()
    return stop
