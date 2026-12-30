from datetime import datetime
from decimal import Decimal

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from app.models import Assignment, Enrollment, Question, Submission, SubmissionAnswer, User


def for_student(db: Session, assignment_id: int, student_id: int) -> Submission | None:
    return db.scalar(
        select(Submission).filter_by(assignment_id=assignment_id, student_id=student_id)
    )


def task_id(db: Session, submission_id: int) -> int | None:
    return db.scalar(select(Submission.assignment_id).where(Submission.id == submission_id))


def get(db: Session, submission_id: int, *, lock: bool = False) -> Submission | None:
    return db.get(Submission, submission_id, with_for_update=lock)


def save_answers(db: Session, paper: Submission, texts: dict[int, str]) -> None:
    if paper.id is None:
        db.add(paper)
        db.flush()
    else:
        db.execute(delete(SubmissionAnswer).where(SubmissionAnswer.submission_id == paper.id))
    db.add_all(
        SubmissionAnswer(
            submission_id=paper.id,
            assignment_id=paper.assignment_id,
            question_id=question_id,
            answer_text=text,
        )
        for question_id, text in texts.items()
    )
    db.flush()


def answers(db: Session, submission_id: int):
    return db.execute(
        select(SubmissionAnswer, Question)
        .join(Question, Question.id == SubmissionAnswer.question_id)
        .where(SubmissionAnswer.submission_id == submission_id)
        .order_by(Question.position)
    ).all()


def roster(db: Session, task: Assignment, cutoff: datetime, class_id: int | None):
    query = (
        select(Enrollment, User, Submission)
        .join(User, User.id == Enrollment.student_id)
        .outerjoin(
            Submission,
            and_(Submission.student_id == User.id, Submission.assignment_id == task.id),
        )
        .where(Enrollment.course_id == task.course_id, Enrollment.enrolled_at < cutoff)
        .order_by(Enrollment.class_id, User.username)
    )
    if task.target_class_id is not None:
        query = query.where(Enrollment.class_id == task.target_class_id)
    if class_id is not None:
        query = query.where(Enrollment.class_id == class_id)
    return db.execute(query).all()


def sum_scores(db: Session, submission_id: int) -> Decimal:
    # Read back the rows flushed in this transaction, before updating the summary.
    db.flush()
    return db.scalar(
        select(func.sum(SubmissionAnswer.score)).where(
            SubmissionAnswer.submission_id == submission_id
        )
    )


def grading_counts(db: Session, assignment_id: int) -> tuple[int, int]:
    total, pending = db.execute(
        select(
            func.count(Submission.id),
            func.count(Submission.id).filter(Submission.status != "graded"),
        ).where(Submission.assignment_id == assignment_id)
    ).one()
    return total, pending


def published_grades(db: Session, student_id: int):
    return db.execute(
        select(
            Assignment,
            Submission,
            SubmissionAnswer,
            Question,
            func.sum(Question.max_score).over(partition_by=Submission.id),
        )
        .join(Submission, Submission.assignment_id == Assignment.id)
        .join(SubmissionAnswer, SubmissionAnswer.submission_id == Submission.id)
        .join(Question, Question.id == SubmissionAnswer.question_id)
        .join(
            Enrollment,
            and_(Enrollment.course_id == Assignment.course_id, Enrollment.student_id == student_id),
        )
        .where(
            Submission.student_id == student_id,
            Submission.status == "graded",
            Assignment.published_at.is_not(None),
            Assignment.grades_published_at.is_not(None),
            or_(
                Assignment.target_class_id.is_(None),
                Assignment.target_class_id == Enrollment.class_id,
            ),
        )
        .order_by(Assignment.grades_published_at.desc(), Assignment.id.desc(), Question.position)
    ).all()
