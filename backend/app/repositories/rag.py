"""All search paths, including exact recovery and historical sources, use visible()."""

from dataclasses import dataclass

from sqlalchemy import and_, func, or_, select, text

from app.core.errors import Conflict, Forbidden, NotFound
from app.models import (
    Conversation,
    Course,
    CourseMaterial as Chunk,
    CourseState,
    Document,
    DocumentVersion as Version,
    Enrollment,
    TurnSource,
)
from app.repositories.courses import enrollment
from app.services.rag import embedding, lexical


@dataclass(frozen=True)
class Scope:
    course: int
    revision: int
    student: int | None = None
    group: int | None = None
    draft: int | None = None
    external: bool = False


def revision(db, course):
    return (
        db.scalar(select(CourseState.revision).where(CourseState.course_id == course))
        or 0
    )


def student_scope(db, uid, course):
    row = enrollment(db, course, uid)
    if not row:
        if not db.get(Course, course):
            raise NotFound("课程不存在")
        raise Forbidden("仅在选学生可使用本课程答疑")
    return Scope(course, revision(db, course), uid, row.class_id)


def conversation(db, uid, cid, course=None, *, lock=False):
    chat = db.get(Conversation, cid, with_for_update=lock, populate_existing=True)
    if not chat or chat.deleted_at:
        raise NotFound("会话不存在或已删除")
    if chat.student_id != uid or (course is not None and chat.course_id != course):
        raise Forbidden("无权访问该会话")
    return chat


def visible(scope):
    query = (
        select(Chunk, Version.version_no, Version.chunk_count)
        .join(
            Version,
            and_(Chunk.version_id == Version.id, Chunk.course_id == Version.course_id),
        )
        .join(
            Document,
            and_(
                Document.id == Version.document_id,
                Document.course_id == Version.course_id,
            ),
        )
        .where(
            Chunk.course_id == scope.course,
            Document.archived_at.is_(None),
            Version.stage == "ready",
            Version.review_status == "approved",
            Chunk.embedding.is_not(None),
            Chunk.embedding_profile == embedding.profile(),
            Chunk.search_vector.is_not(None),
            Chunk.lexical_profile == lexical.PROFILE,
        )
    )
    if scope.student is not None:
        query = query.join(
            Enrollment,
            and_(
                Enrollment.course_id == Chunk.course_id,
                Enrollment.student_id == scope.student,
            ),
        ).where(
            Enrollment.withdrawn_at.is_(None),
            or_(
                Version.target_class_id.is_(None),
                Version.target_class_id == Enrollment.class_id,
            ),
        )
    else:
        query = query.where(
            or_(
                Version.target_class_id.is_(None),
                Version.target_class_id == scope.group,
            )
        )
    if scope.student is None and scope.draft:
        query = query.where(Version.id == scope.draft, Version.visibility == "draft")
    else:
        query = query.where(Version.visibility == "published")
    if scope.external:
        query = query.where(Version.allow_external.is_(True))
    return query


def verify(db, scope, ids=()):
    if revision(db, scope.course) != scope.revision:
        raise Conflict("课程资料已更新，请重新提问")
    if ids:
        found = db.scalars(
            visible(scope).where(Chunk.id.in_(ids)).with_only_columns(Chunk.id)
        ).all()
        if set(found) != set(ids):
            raise Conflict("资料权限已变化，请重新提问")


def semantic(db, scope, vector):
    db.execute(text("SET LOCAL hnsw.ef_search = 100"))
    db.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    dist = Chunk.embedding.cosine_distance(vector)
    base = visible(scope)
    rows = db.execute(
        base.with_only_columns(Chunk.id, dist).order_by(dist).limit(20)
    ).all()
    if (
        len(rows) < 20
        and db.scalar(base.with_only_columns(Chunk.id).offset(len(rows)).limit(1))
        is not None
    ):
        allowed = (
            base.with_only_columns(Chunk.id, Chunk.embedding)
            .cte("allowed")
            .prefix_with("MATERIALIZED")
        )
        distance = allowed.c.embedding.cosine_distance(vector)
        rows = db.execute(
            select(allowed.c.id, distance).order_by(distance, allowed.c.id).limit(20)
        ).all()
    return {cid: 1.0 - d for cid, d in rows}


def keywords(db, scope, words):
    if not words:
        return {}
    query = func.to_tsquery("simple", " | ".join("'" + word + "'" for word in words))
    rank = func.ts_rank_cd(Chunk.search_vector, query)
    rows = db.execute(
        visible(scope)
        .with_only_columns(Chunk.id, rank)
        .where(Chunk.search_vector.bool_op("@@")(query))
        .order_by(rank.desc(), Chunk.id)
        .limit(20)
    )
    return {cid: float(score) for cid, score in rows}


def sources(db, scope, turn_id):
    rows = db.execute(
        visible(scope)
        .join(
            TurnSource,
            and_(
                TurnSource.chunk_id == Chunk.id, TurnSource.course_id == Chunk.course_id
            ),
        )
        .add_columns(TurnSource.slot, TurnSource.cited)
        .where(TurnSource.turn_id == turn_id)
        .order_by(TurnSource.slot)
    ).all()
    count = db.scalar(
        select(func.count())
        .select_from(TurnSource)
        .where(TurnSource.turn_id == turn_id)
    )
    if len(rows) != count:
        raise Conflict("引用已失效，请重新提问")
    return rows
