from typing import Literal

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from app.models import Assignment, Course, Enrollment, Question, Submission, User

Lock = Literal["share", "update"]


def get(db: Session, assignment_id: int, lock: Lock | None = None) -> Assignment | None:
    query = select(Assignment).where(Assignment.id == assignment_id)
    if lock:
        query = query.with_for_update(read=lock == "share")
        query = query.execution_options(populate_existing=True)
    return db.scalar(query)


def visible_tasks(db: Session, user: User, course_id: int | None, kind: str | None):
    max_score = (
        select(func.sum(Question.max_score))
        .where(Question.assignment_id == Assignment.id)
        .scalar_subquery()
    )
    query = select(Assignment, max_score).order_by(
        Assignment.starts_at.desc(), Assignment.id.desc()
    )
    if user.role == "teacher":
        query = query.join(Course).where(Course.teacher_id == user.id)
    else:
        query = (
            query.join(Enrollment, Enrollment.course_id == Assignment.course_id)
            .outerjoin(
                Submission,
                and_(Submission.assignment_id == Assignment.id, Submission.student_id == user.id),
            )
            .add_columns(Enrollment, Submission.status)
            .where(
                Enrollment.student_id == user.id,
                Enrollment.withdrawn_at.is_(None),
                Assignment.published_at.is_not(None),
                or_(
                    Assignment.target_class_id.is_(None),
                    Assignment.target_class_id == Enrollment.class_id,
                ),
            )
        )
    if course_id is not None:
        query = query.where(Assignment.course_id == course_id)
    if kind is not None:
        query = query.where(Assignment.type == kind)
    return db.execute(query).all()


def questions(db: Session, assignment_id: int) -> list[Question]:
    return list(
        db.scalars(
            select(Question).filter_by(assignment_id=assignment_id).order_by(Question.position)
        )
    )


def save(db: Session, task: Assignment, items: list[Question] | None) -> None:
    db.add(task)
    db.flush()
    if items is not None:
        db.execute(delete(Question).where(Question.assignment_id == task.id))
        for question in items:
            question.assignment_id = task.id
        db.add_all(items)
        db.flush()
