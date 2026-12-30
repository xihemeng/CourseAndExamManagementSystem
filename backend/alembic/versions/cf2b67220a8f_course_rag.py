"""course_rag

Revision ID: cf2b67220a8f
Revises: b2d687c14f61
Create Date: 2026-12-30 22:25:08.557812

"""

from typing import Sequence, Union

from alembic import op
from pgvector.sqlalchemy import Vector
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "cf2b67220a8f"
down_revision: Union[str, Sequence[str], None] = "b2d687c14f61"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "qa_conversations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["course_id"], ["courses.id"], name=op.f("fk_qa_conversations_course_id")
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["users.id"], name=op.f("fk_qa_conversations_student_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_qa_conversations")),
        sa.UniqueConstraint(
            "id", "course_id", name=op.f("uq_qa_conversations_id_course_id")
        ),
    )
    op.create_index(
        "ix_qa_student_courses",
        "qa_conversations",
        ["student_id", "course_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "rag_course_state",
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(
            ["course_id"], ["courses.id"], name=op.f("fk_rag_course_state_course_id")
        ),
        sa.PrimaryKeyConstraint("course_id", name=op.f("pk_rag_course_state")),
    )
    op.create_table(
        "rag_documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["course_id"], ["courses.id"], name=op.f("fk_rag_documents_course_id")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_rag_documents_created_by")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rag_documents")),
        sa.UniqueConstraint(
            "id", "course_id", name=op.f("uq_rag_documents_id_course_id")
        ),
    )
    op.create_index(
        op.f("ix_rag_documents_course_id"), "rag_documents", ["course_id"], unique=False
    )
    op.create_table(
        "qa_turns",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("client_request_id", sa.String(length=64), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column(
            "status", sa.String(length=16), server_default="pending", nullable=False
        ),
        sa.Column("result", sa.String(length=32), nullable=True),
        sa.Column("kb_revision", sa.Integer(), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("elapsed_ms", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["conversation_id", "course_id"],
            ["qa_conversations.id", "qa_conversations.course_id"],
            name=op.f("fk_qa_turns_conversation_id_course_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_qa_turns")),
        sa.UniqueConstraint(
            "conversation_id",
            "client_request_id",
            name=op.f("uq_qa_turns_conversation_id_client_request_id"),
        ),
        sa.UniqueConstraint("id", "course_id", name=op.f("uq_qa_turns_id_course_id")),
    )
    op.create_index(
        "uq_qa_in_progress",
        "qa_turns",
        ["conversation_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'streaming')"),
    )
    op.create_table(
        "rag_document_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("uploaded_by", sa.Integer(), nullable=False),
        sa.Column("upload_request_id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("file_type", sa.String(length=8), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("storage_key", sa.String(length=32), nullable=False),
        sa.Column("source_hash", sa.String(length=64), nullable=False),
        sa.Column("normalized_text", sa.Text(), nullable=True),
        sa.Column("target_class_id", sa.Integer(), nullable=True),
        sa.Column(
            "allow_external", sa.Boolean(), server_default="false", nullable=False
        ),
        sa.Column(
            "stage", sa.String(length=16), server_default="queued", nullable=False
        ),
        sa.Column(
            "visibility", sa.String(length=16), server_default="draft", nullable=False
        ),
        sa.Column(
            "review_status",
            sa.String(length=16),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("reviewed_by", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("chunk_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("indexed_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("parser_version", sa.String(length=32), nullable=False),
        sa.Column("chunk_profile", sa.String(length=150), nullable=False),
        sa.Column("warning", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("lease_token", sa.String(length=32), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "stage IN ('queued','processing','chunked','indexing','ready','failed')",
            name=op.f("ck_rag_document_versions_stage"),
        ),
        sa.CheckConstraint(
            "visibility <> 'published' OR (stage = 'ready' AND review_status = 'approved' AND chunk_count > 0 AND indexed_count = chunk_count)",
            name=op.f("ck_rag_document_versions_publish"),
        ),
        sa.CheckConstraint(
            "visibility IN ('draft','retired','published')",
            name=op.f("ck_rag_document_versions_visibility"),
        ),
        sa.ForeignKeyConstraint(
            ["course_id", "target_class_id"],
            ["course_classes.course_id", "course_classes.class_id"],
            name=op.f("fk_rag_document_versions_course_id_target_class_id"),
        ),
        sa.ForeignKeyConstraint(
            ["document_id", "course_id"],
            ["rag_documents.id", "rag_documents.course_id"],
            name=op.f("fk_rag_document_versions_document_id_course_id"),
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
            name=op.f("fk_rag_document_versions_reviewed_by"),
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["users.id"],
            name=op.f("fk_rag_document_versions_uploaded_by"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rag_document_versions")),
        sa.UniqueConstraint(
            "course_id", "uploaded_by", "upload_request_id", name="uq_rag_upload"
        ),
        sa.UniqueConstraint(
            "document_id",
            "version_no",
            name=op.f("uq_rag_document_versions_document_id_version_no"),
        ),
        sa.UniqueConstraint(
            "id", "course_id", name=op.f("uq_rag_document_versions_id_course_id")
        ),
        sa.UniqueConstraint(
            "storage_key", name=op.f("uq_rag_document_versions_storage_key")
        ),
    )
    op.create_index(
        op.f("ix_rag_document_versions_stage"),
        "rag_document_versions",
        ["stage"],
        unique=False,
    )
    op.create_index(
        "uq_rag_published",
        "rag_document_versions",
        ["document_id"],
        unique=True,
        postgresql_where=sa.text("visibility = 'published'"),
    )
    op.add_column(
        "course_materials", sa.Column("version_id", sa.Integer(), nullable=True)
    )
    op.add_column("course_materials", sa.Column("locator", sa.Text(), nullable=True))
    op.add_column(
        "course_materials", sa.Column("start_char", sa.Integer(), nullable=True)
    )
    op.add_column(
        "course_materials", sa.Column("end_char", sa.Integer(), nullable=True)
    )
    op.add_column(
        "course_materials", sa.Column("token_count", sa.Integer(), nullable=True)
    )
    op.add_column(
        "course_materials",
        sa.Column("content_hash", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "course_materials", sa.Column("embedding", Vector(768), nullable=True)
    )
    op.add_column(
        "course_materials",
        sa.Column("embedding_profile", sa.String(length=150), nullable=True),
    )
    op.add_column(
        "course_materials",
        sa.Column("search_vector", postgresql.TSVECTOR(), nullable=True),
    )
    op.add_column(
        "course_materials",
        sa.Column("lexical_profile", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_course_materials_course_id_version_id",
        "course_materials",
        ["course_id", "version_id"],
        unique=False,
    )
    op.create_index(
        "ix_course_materials_embedding_hnsw",
        "course_materials",
        ["embedding"],
        unique=False,
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
        postgresql_with={"m": 16, "ef_construction": 64},
    )
    op.create_index(
        "ix_course_materials_search_vector",
        "course_materials",
        ["search_vector"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_unique_constraint(
        op.f("uq_course_materials_id_course_id"),
        "course_materials",
        ["id", "course_id"],
    )
    op.create_unique_constraint(
        op.f("uq_course_materials_version_id_chunk_index"),
        "course_materials",
        ["version_id", "chunk_index"],
    )
    op.create_foreign_key(
        op.f("fk_course_materials_version_id_course_id"),
        "course_materials",
        "rag_document_versions",
        ["version_id", "course_id"],
        ["id", "course_id"],
    )
    op.create_table(
        "qa_turn_sources",
        sa.Column("turn_id", sa.Integer(), nullable=False),
        sa.Column("slot", sa.String(length=4), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("chunk_id", sa.Integer(), nullable=False),
        sa.Column("cited", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["chunk_id", "course_id"],
            ["course_materials.id", "course_materials.course_id"],
            name=op.f("fk_qa_turn_sources_chunk_id_course_id"),
        ),
        sa.ForeignKeyConstraint(
            ["turn_id", "course_id"],
            ["qa_turns.id", "qa_turns.course_id"],
            name=op.f("fk_qa_turn_sources_turn_id_course_id"),
        ),
        sa.PrimaryKeyConstraint("turn_id", "slot", name=op.f("pk_qa_turn_sources")),
    )


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT FROM rag_documents) OR EXISTS (SELECT FROM qa_conversations)"
        )
    ):
        raise RuntimeError(
            "Downgrade would discard course documents or student conversations."
        )
    op.drop_table("qa_turn_sources")
    op.drop_constraint(
        op.f("fk_course_materials_version_id_course_id"),
        "course_materials",
        type_="foreignkey",
    )
    op.drop_constraint(
        op.f("uq_course_materials_version_id_chunk_index"),
        "course_materials",
        type_="unique",
    )
    op.drop_constraint(
        op.f("uq_course_materials_id_course_id"), "course_materials", type_="unique"
    )
    op.drop_index(
        "ix_course_materials_search_vector",
        table_name="course_materials",
        postgresql_using="gin",
    )
    op.drop_index(
        "ix_course_materials_embedding_hnsw",
        table_name="course_materials",
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
        postgresql_with={"m": 16, "ef_construction": 64},
    )
    op.drop_index(
        "ix_course_materials_course_id_version_id", table_name="course_materials"
    )
    op.drop_column("course_materials", "lexical_profile")
    op.drop_column("course_materials", "search_vector")
    op.drop_column("course_materials", "embedding_profile")
    op.drop_column("course_materials", "embedding")
    op.drop_column("course_materials", "content_hash")
    op.drop_column("course_materials", "token_count")
    op.drop_column("course_materials", "end_char")
    op.drop_column("course_materials", "start_char")
    op.drop_column("course_materials", "locator")
    op.drop_column("course_materials", "version_id")
    op.drop_index(
        "uq_rag_published",
        table_name="rag_document_versions",
        postgresql_where=sa.text("visibility = 'published'"),
    )
    op.drop_index(
        op.f("ix_rag_document_versions_stage"), table_name="rag_document_versions"
    )
    op.drop_table("rag_document_versions")
    op.drop_index(
        "uq_qa_in_progress",
        table_name="qa_turns",
        postgresql_where=sa.text("status IN ('pending', 'streaming')"),
    )
    op.drop_table("qa_turns")
    op.drop_index(op.f("ix_rag_documents_course_id"), table_name="rag_documents")
    op.drop_table("rag_documents")
    op.drop_table("rag_course_state")
    op.drop_index("ix_qa_student_courses", table_name="qa_conversations")
    op.drop_table("qa_conversations")
