from datetime import datetime

from pgvector.sqlalchemy import Vector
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
)
from sqlalchemy.dialects.postgresql import TSTZMULTIRANGE, TSVECTOR, MultiRange
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Class(Base):
    __tablename__ = "classes"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(100))


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "(role = 'student' AND class_id IS NOT NULL) OR "
            "(role IN ('teacher', 'admin') AND class_id IS NULL)",
            name="role_class",
        ),
        # Enrollment references the student's actual class as a pair.
        UniqueConstraint("id", "class_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(server_default="true")
    must_change_password: Mapped[bool] = mapped_column(server_default="false")
    session_version: Mapped[int] = mapped_column(server_default="0")
    role: Mapped[str] = mapped_column(String(16))
    class_id: Mapped[int | None] = mapped_column(ForeignKey("classes.id"))


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)


class CourseClass(Base):
    __tablename__ = "course_classes"

    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), primary_key=True)


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (
        UniqueConstraint("course_id", "student_id"),
        ForeignKeyConstraint(
            ["course_id", "class_id"],
            ["course_classes.course_id", "course_classes.class_id"],
        ),
        ForeignKeyConstraint(
            ["student_id", "class_id"], ["users.id", "users.class_id"]
        ),
        Index("ix_enrollments_course_id_class_id", "course_id", "class_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int]
    student_id: Mapped[int]
    class_id: Mapped[int]
    enrolled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Deadlines during a completed withdrawal must not become missing work on return.
    absences: Mapped[MultiRange[datetime]] = mapped_column(
        TSTZMULTIRANGE, server_default="{}"
    )


class CourseMaterial(Base):
    __tablename__ = "course_materials"
    __table_args__ = (
        ForeignKeyConstraint(
            ["version_id", "course_id"],
            ["rag_document_versions.id", "rag_document_versions.course_id"],
        ),
        UniqueConstraint("id", "course_id"),
        UniqueConstraint("version_id", "chunk_index"),
        Index("ix_course_materials_course_id_version_id", "course_id", "version_id"),
        Index(
            "ix_course_materials_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_with={"m": 16, "ef_construction": 64},
        ),
        Index(
            "ix_course_materials_search_vector", "search_vector", postgresql_using="gin"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    chunk_index: Mapped[int]
    source_file: Mapped[str | None] = mapped_column(Text)
    # Legacy rows remain detached and cannot be returned by an authorized join.
    version_id: Mapped[int | None]
    locator: Mapped[str | None] = mapped_column(Text)
    start_char: Mapped[int | None]
    end_char: Mapped[int | None]
    token_count: Mapped[int | None]
    content_hash: Mapped[str | None] = mapped_column(String(64))
    embedding: Mapped[list[float] | None] = mapped_column(Vector(768), deferred=True)
    embedding_profile: Mapped[str | None] = mapped_column(String(150))
    search_vector: Mapped[str | None] = mapped_column(TSVECTOR, deferred=True)
    lexical_profile: Mapped[str | None] = mapped_column(String(64))
