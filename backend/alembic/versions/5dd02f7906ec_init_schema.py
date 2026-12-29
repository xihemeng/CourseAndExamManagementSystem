"""init schema

Revision ID: 5dd02f7906ec
Revises:
Create Date: 2026-12-30 04:40:15.262855

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "5dd02f7906ec"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "classes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_classes")),
        sa.UniqueConstraint("code", name=op.f("uq_classes_code")),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("class_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "(role = 'student' AND class_id IS NOT NULL) OR (role IN ('teacher', 'admin') AND class_id IS NULL)",
            name=op.f("ck_users_role_class"),
        ),
        sa.ForeignKeyConstraint(["class_id"], ["classes.id"], name=op.f("fk_users_class_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("id", "class_id", name=op.f("uq_users_id_class_id")),
        sa.UniqueConstraint("username", name=op.f("uq_users_username")),
    )
    op.create_table(
        "courses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("teacher_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["teacher_id"], ["users.id"], name=op.f("fk_courses_teacher_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_courses")),
    )
    op.create_index(op.f("ix_courses_teacher_id"), "courses", ["teacher_id"], unique=False)
    op.create_table(
        "course_classes",
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("class_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["class_id"], ["classes.id"], name=op.f("fk_course_classes_class_id")
        ),
        sa.ForeignKeyConstraint(
            ["course_id"], ["courses.id"], name=op.f("fk_course_classes_course_id")
        ),
        sa.PrimaryKeyConstraint("course_id", "class_id", name=op.f("pk_course_classes")),
    )
    op.create_table(
        "course_materials",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("source_file", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["course_id"], ["courses.id"], name=op.f("fk_course_materials_course_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_course_materials")),
    )
    op.create_index(
        op.f("ix_course_materials_course_id"), "course_materials", ["course_id"], unique=False
    )
    op.create_table(
        "assignments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("target_class_id", sa.Integer(), nullable=True),
        sa.Column("type", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("grades_published_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("type IN ('homework', 'test')", name=op.f("ck_assignments_type")),
        sa.CheckConstraint("starts_at < ends_at", name=op.f("ck_assignments_time_range")),
        sa.ForeignKeyConstraint(
            ["course_id", "target_class_id"],
            ["course_classes.course_id", "course_classes.class_id"],
            name=op.f("fk_assignments_course_id_target_class_id"),
        ),
        sa.ForeignKeyConstraint(
            ["course_id"], ["courses.id"], name=op.f("fk_assignments_course_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assignments")),
    )
    op.create_index(op.f("ix_assignments_course_id"), "assignments", ["course_id"], unique=False)
    op.create_table(
        "enrollments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("class_id", sa.Integer(), nullable=False),
        sa.Column(
            "enrolled_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["course_id", "class_id"],
            ["course_classes.course_id", "course_classes.class_id"],
            name=op.f("fk_enrollments_course_id_class_id"),
        ),
        sa.ForeignKeyConstraint(
            ["student_id", "class_id"],
            ["users.id", "users.class_id"],
            name=op.f("fk_enrollments_student_id_class_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_enrollments")),
        sa.UniqueConstraint(
            "course_id", "student_id", name=op.f("uq_enrollments_course_id_student_id")
        ),
    )
    op.create_index(
        "ix_enrollments_course_id_class_id", "enrollments", ["course_id", "class_id"], unique=False
    )
    op.create_table(
        "questions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("assignment_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("knowledge_point", sa.String(length=100), nullable=False),
        sa.Column("max_score", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.CheckConstraint("max_score > 0", name=op.f("ck_questions_positive_max_score")),
        sa.ForeignKeyConstraint(
            ["assignment_id"], ["assignments.id"], name=op.f("fk_questions_assignment_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_questions")),
        sa.UniqueConstraint(
            "assignment_id", "position", name=op.f("uq_questions_assignment_id_position")
        ),
        sa.UniqueConstraint("id", "assignment_id", name=op.f("uq_questions_id_assignment_id")),
    )
    op.create_index(
        op.f("ix_questions_knowledge_point"), "questions", ["knowledge_point"], unique=False
    )
    op.create_table(
        "submissions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("assignment_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("file_path", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="submitted", nullable=False),
        sa.Column("total_score", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("graded_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(status = 'submitted' AND total_score IS NULL AND graded_at IS NULL) OR (status = 'graded' AND total_score IS NOT NULL AND total_score >= 0 AND graded_at IS NOT NULL)",
            name=op.f("ck_submissions_grading"),
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id"], ["assignments.id"], name=op.f("fk_submissions_assignment_id")
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["users.id"], name=op.f("fk_submissions_student_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_submissions")),
        sa.UniqueConstraint(
            "assignment_id", "student_id", name=op.f("uq_submissions_assignment_id_student_id")
        ),
        sa.UniqueConstraint("id", "assignment_id", name=op.f("uq_submissions_id_assignment_id")),
    )
    op.create_table(
        "submission_answers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("submission_id", sa.Integer(), nullable=False),
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("assignment_id", sa.Integer(), nullable=False),
        sa.Column("answer_text", sa.Text(), server_default="", nullable=False),
        sa.Column("score", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("is_correct", sa.Boolean(), nullable=True),
        sa.CheckConstraint(
            "(score IS NULL AND is_correct IS NULL) OR (score IS NOT NULL AND score >= 0 AND is_correct IS NOT NULL)",
            name=op.f("ck_submission_answers_grading"),
        ),
        sa.ForeignKeyConstraint(
            ["question_id", "assignment_id"],
            ["questions.id", "questions.assignment_id"],
            name=op.f("fk_submission_answers_question_id_assignment_id"),
        ),
        sa.ForeignKeyConstraint(
            ["submission_id", "assignment_id"],
            ["submissions.id", "submissions.assignment_id"],
            name=op.f("fk_submission_answers_submission_id_assignment_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_submission_answers")),
        sa.UniqueConstraint(
            "submission_id",
            "question_id",
            name=op.f("uq_submission_answers_submission_id_question_id"),
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("submission_answers")
    op.drop_table("submissions")
    op.drop_index(op.f("ix_questions_knowledge_point"), table_name="questions")
    op.drop_table("questions")
    op.drop_index("ix_enrollments_course_id_class_id", table_name="enrollments")
    op.drop_table("enrollments")
    op.drop_index(op.f("ix_assignments_course_id"), table_name="assignments")
    op.drop_table("assignments")
    op.drop_index(op.f("ix_course_materials_course_id"), table_name="course_materials")
    op.drop_table("course_materials")
    op.drop_table("course_classes")
    op.drop_index(op.f("ix_courses_teacher_id"), table_name="courses")
    op.drop_table("courses")
    op.drop_table("users")
    op.drop_table("classes")
