from typing import Annotated
from fastapi import APIRouter, Depends, Form, Query, UploadFile
from sqlalchemy import select

from app.api.deps import Database, Teacher
from app.core.errors import Conflict, NotFound
from app.models import CourseMaterial as Chunk
from app.repositories import rag
from app.schemas.materials import (
    VersionInfo,
    ChunkInfo,
    Review,
    SearchResult,
    Trial,
    Uploaded,
)
from app.services import courses
from app.services.rag import config, materials, retrieval


def enabled():
    if not config.rag_enabled:
        raise NotFound("课程答疑未启用")


router = APIRouter(
    prefix="/courses/{course_id}/materials",
    tags=["课程知识库"],
    dependencies=[Depends(enabled)],
)
Title = Annotated[str, Form(min_length=1, max_length=200)]
RequestID = Annotated[str, Form(pattern="^[a-zA-Z0-9_-]{1,64}$")]


@router.post("", status_code=202)
def upload(
    db: Database,
    user: Teacher,
    course_id: int,
    file: UploadFile,
    title: Title,
    upload_request_id: RequestID,
) -> Uploaded:
    return Uploaded(
        version_id=materials.upload(db, user, course_id, file, title, upload_request_id)
    )


@router.post("/{document_id}/versions", status_code=202)
def replace(
    db: Database,
    user: Teacher,
    course_id: int,
    document_id: int,
    file: UploadFile,
    title: Title,
    upload_request_id: RequestID,
) -> Uploaded:
    return Uploaded(
        version_id=materials.upload(
            db, user, course_id, file, title, upload_request_id, document_id
        )
    )


@router.get("")
def versions(db: Database, user: Teacher, course_id: int) -> list[VersionInfo]:
    courses.owned_course(db, user, course_id)
    return materials.versions(db, course_id)


@router.get("/versions/{vid}/chunks")
def preview(
    db: Database,
    user: Teacher,
    course_id: int,
    vid: int,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[ChunkInfo]:
    courses.owned_course(db, user, course_id)
    materials.version(db, course_id, vid)
    rows = db.scalars(
        select(Chunk)
        .filter_by(version_id=vid, course_id=course_id)
        .order_by(Chunk.chunk_index)
        .offset(offset)
        .limit(limit)
    )
    return [ChunkInfo.model_validate(row) for row in rows]


@router.get("/versions/{vid}/text")
def original_text(db: Database, user: Teacher, course_id: int, vid: int) -> str:
    courses.owned_course(db, user, course_id)
    row = materials.version(db, course_id, vid)
    if not row.normalized_text:
        raise Conflict("原文尚不可用")
    return row.normalized_text


@router.post("/versions/{vid}/review", status_code=204)
def review(db: Database, user: Teacher, course_id: int, vid: int, data: Review):
    materials.change(db, user, course_id, vid, "review", data)


@router.post("/versions/{vid}/retry", status_code=204)
def retry(db: Database, user: Teacher, course_id: int, vid: int):
    materials.change(db, user, course_id, vid, "retry")


@router.post("/versions/{vid}/publish", status_code=204)
def publish(db: Database, user: Teacher, course_id: int, vid: int):
    materials.change(db, user, course_id, vid, "publish")


@router.post("/versions/{vid}/withdraw", status_code=204)
def withdraw(db: Database, user: Teacher, course_id: int, vid: int):
    materials.change(db, user, course_id, vid, "withdraw")


@router.patch("/versions/{vid}/external", status_code=204)
def revoke(db: Database, user: Teacher, course_id: int, vid: int):
    materials.change(db, user, course_id, vid, "external")


@router.delete("/{document_id}", status_code=204)
def archive(db: Database, user: Teacher, course_id: int, document_id: int):
    materials.archive(db, user, course_id, document_id)


@router.post("/search")
def search(db: Database, user: Teacher, course_id: int, data: Trial) -> SearchResult:
    courses.owned_course(db, user, course_id)
    courses.check_class(db, course_id, data.class_id)
    if data.version_id is not None:
        row = materials.version(db, course_id, data.version_id)
        if row.visibility != "draft" or row.stage != "ready":
            raise Conflict("只能指定就绪的草稿试问")
    scope = rag.Scope(
        course_id,
        rag.revision(db, course_id),
        group=data.class_id,
        draft=data.version_id,
    )
    return retrieval.search(db, scope, data.question)
