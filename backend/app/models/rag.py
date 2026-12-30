"""Only teacher-supplied documents can own searchable chunks."""

from datetime import datetime
from typing import Annotated

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

Created = Annotated[
    datetime, mapped_column(DateTime(timezone=True), server_default=func.now())
]
Timestamp = Annotated[datetime, mapped_column(DateTime(timezone=True))]


class CourseState(Base):
    __tablename__ = "rag_course_state"

    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(server_default="0")


class Document(Base):
    __tablename__ = "rag_documents"
    __table_args__ = (UniqueConstraint("id", "course_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    archived_at: Mapped[Timestamp | None]


class DocumentVersion(Base):
    __tablename__ = "rag_document_versions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["document_id", "course_id"],
            ["rag_documents.id", "rag_documents.course_id"],
        ),
        ForeignKeyConstraint(
            ["course_id", "target_class_id"],
            ["course_classes.course_id", "course_classes.class_id"],
        ),
        UniqueConstraint("document_id", "version_no"),
        UniqueConstraint("id", "course_id"),
        UniqueConstraint(
            "course_id", "uploaded_by", "upload_request_id", name="uq_rag_upload"
        ),
        Index(
            "uq_rag_published",
            "document_id",
            unique=True,
            postgresql_where=text("visibility = 'published'"),
        ),
        CheckConstraint(
            "stage IN ('queued','processing','chunked','indexing','ready','failed')",
            name="stage",
        ),
        CheckConstraint(
            "visibility IN ('draft','retired','published')", name="visibility"
        ),
        CheckConstraint(
            "visibility <> 'published' OR (stage = 'ready' AND review_status = 'approved' AND chunk_count > 0 AND indexed_count = chunk_count)",
            name="publish",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int]
    course_id: Mapped[int]
    version_no: Mapped[int]
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    upload_request_id: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200))
    file_type: Mapped[str] = mapped_column(String(8))
    file_name: Mapped[str] = mapped_column(Text)
    storage_key: Mapped[str] = mapped_column(String(32), unique=True)
    source_hash: Mapped[str] = mapped_column(String(64))
    normalized_text: Mapped[str | None] = mapped_column(Text, deferred=True)
    target_class_id: Mapped[int | None]
    allow_external: Mapped[bool] = mapped_column(server_default="false")
    stage: Mapped[str] = mapped_column(String(16), server_default="queued", index=True)
    visibility: Mapped[str] = mapped_column(String(16), server_default="draft")
    review_status: Mapped[str] = mapped_column(String(16), server_default="pending")
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[Timestamp | None]
    created_at: Mapped[Created]
    published_at: Mapped[Timestamp | None]
    chunk_count: Mapped[int] = mapped_column(server_default="0")
    indexed_count: Mapped[int] = mapped_column(server_default="0")
    parser_version: Mapped[str] = mapped_column(String(32))
    chunk_profile: Mapped[str] = mapped_column(String(150))
    warning: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(String(64))
    attempt_count: Mapped[int] = mapped_column(server_default="0")
    lease_token: Mapped[str | None] = mapped_column(String(32))
    lease_until: Mapped[Timestamp | None]


class Conversation(Base):
    __tablename__ = "qa_conversations"
    __table_args__ = (
        UniqueConstraint("id", "course_id"),
        Index("ix_qa_student_courses", "student_id", "course_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[Created]
    deleted_at: Mapped[Timestamp | None]


class Turn(Base):
    __tablename__ = "qa_turns"
    __table_args__ = (
        ForeignKeyConstraint(
            ["conversation_id", "course_id"],
            ["qa_conversations.id", "qa_conversations.course_id"],
        ),
        UniqueConstraint("id", "course_id"),
        UniqueConstraint("conversation_id", "client_request_id"),
        Index(
            "uq_qa_in_progress",
            "conversation_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'streaming')"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int]
    course_id: Mapped[int]
    client_request_id: Mapped[str] = mapped_column(String(64))
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), server_default="pending")
    result: Mapped[str | None] = mapped_column(String(32))
    kb_revision: Mapped[int]
    model: Mapped[str | None] = mapped_column(String(120))
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    elapsed_ms: Mapped[int | None]
    created_at: Mapped[Created]
    finished_at: Mapped[Timestamp | None]


class TurnSource(Base):
    __tablename__ = "qa_turn_sources"
    __table_args__ = (
        ForeignKeyConstraint(
            ["turn_id", "course_id"], ["qa_turns.id", "qa_turns.course_id"]
        ),
        ForeignKeyConstraint(
            ["chunk_id", "course_id"],
            ["course_materials.id", "course_materials.course_id"],
        ),
    )

    turn_id: Mapped[int] = mapped_column(primary_key=True)
    slot: Mapped[str] = mapped_column(String(4), primary_key=True)
    course_id: Mapped[int]
    chunk_id: Mapped[int]
    cited: Mapped[bool]
