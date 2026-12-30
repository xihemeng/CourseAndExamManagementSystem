from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (
        CheckConstraint("type IN ('homework', 'test')", name="type"),
        CheckConstraint("starts_at < ends_at", name="time_range"),
        ForeignKeyConstraint(
            ["course_id", "target_class_id"],
            ["course_classes.course_id", "course_classes.class_id"],
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # When target_class_id is NULL, the composite FK alone would skip this check.
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), index=True)
    target_class_id: Mapped[int | None]
    type: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(200))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    grades_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (
        UniqueConstraint("assignment_id", "position"),
        UniqueConstraint("id", "assignment_id"),
        CheckConstraint("max_score > 0", name="positive_max_score"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id"))
    position: Mapped[int]
    content: Mapped[str] = mapped_column(Text)
    knowledge_point: Mapped[str] = mapped_column(String(100), index=True)
    max_score: Mapped[Decimal] = mapped_column(Numeric(10, 2))


class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = (
        UniqueConstraint("assignment_id", "student_id"),
        UniqueConstraint("id", "assignment_id"),
        CheckConstraint(
            "(status = 'submitted' AND total_score IS NULL AND graded_at IS NULL) OR "
            "(status = 'graded' AND total_score IS NOT NULL AND total_score >= 0 "
            "AND graded_at IS NOT NULL)",
            name="grading",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    file_path: Mapped[str | None] = mapped_column(Text)
    file_name: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), server_default="submitted")
    total_score: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    graded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SubmissionAnswer(Base):
    __tablename__ = "submission_answers"
    __table_args__ = (
        UniqueConstraint("submission_id", "question_id"),
        # Both parents must match the same assignment_id.
        ForeignKeyConstraint(
            ["submission_id", "assignment_id"], ["submissions.id", "submissions.assignment_id"]
        ),
        ForeignKeyConstraint(
            ["question_id", "assignment_id"], ["questions.id", "questions.assignment_id"]
        ),
        CheckConstraint(
            "(score IS NULL AND is_correct IS NULL) OR "
            "(score IS NOT NULL AND score >= 0 AND is_correct IS NOT NULL)",
            name="grading",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int]
    question_id: Mapped[int]
    assignment_id: Mapped[int]
    answer_text: Mapped[str] = mapped_column(Text, server_default="")
    score: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    is_correct: Mapped[bool | None]
