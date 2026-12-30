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


def roster_query():
    """One row per required student and task, even if no paper was submitted."""
    deadline = func.least(Assignment.ends_at, Assignment.closed_at)
    return (
        select(Enrollment, Submission)
        .select_from(Assignment)
        .join(
            Enrollment,
            and_(
                Enrollment.course_id == Assignment.course_id,
                # PostgreSQL LEAST ignores a NULL closed_at, matching assignments.deadline.
                Enrollment.enrolled_at < deadline,
                or_(
                    Assignment.target_class_id.is_(None),
                    Assignment.target_class_id == Enrollment.class_id,
                ),
            ),
        )
        .outerjoin(
            Submission,
            and_(
                Submission.student_id == Enrollment.student_id,
                Submission.assignment_id == Assignment.id,
            ),
        )
        # Submitted papers remain gradable after a withdrawal. Otherwise only
        # count students who were enrolled at the effective deadline.
        .where(
            or_(
                Submission.id.is_not(None),
                and_(
                    or_(Enrollment.withdrawn_at.is_(None), Enrollment.withdrawn_at >= deadline),
                    ~Enrollment.absences.contains(deadline),
                ),
            )
        )
    )


def roster(db: Session, task: Assignment, class_id: int | None):
    query = (
        roster_query()
        .join(User, User.id == Enrollment.student_id)
        .with_only_columns(Enrollment, User, Submission)
        .where(Assignment.id == task.id, Assignment.course_id == task.course_id)
        .order_by(Enrollment.class_id, User.username)
    )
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


def published_query(student_id: int):
    return roster_query().where(
        Enrollment.student_id == student_id,
        Submission.status == "graded",
        Assignment.published_at.is_not(None),
        Assignment.grades_published_at.is_not(None),
    )


def published_grades(db: Session, student_id: int):
    return db.execute(
        published_query(student_id)
        .join(SubmissionAnswer, SubmissionAnswer.submission_id == Submission.id)
        .join(Question, Question.id == SubmissionAnswer.question_id)
        .with_only_columns(
            Assignment,
            Submission,
            SubmissionAnswer,
            Question,
            func.sum(Question.max_score).over(partition_by=Submission.id),
        )
        .order_by(
            Assignment.grades_published_at.desc(), Assignment.id.desc(), Question.position
        )
    ).all()
