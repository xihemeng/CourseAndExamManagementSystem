from sqlalchemy import func, select, true, tuple_
from sqlalchemy.orm import Session

from app.models import Assignment, Course, Enrollment, Question, Submission, SubmissionAnswer
from app.repositories.submissions import published_query, roster_query


def _class_papers(task: Assignment, class_id: int, teacher_id: int):
    return (
        roster_query()
        .join(Course, Course.id == Assignment.course_id)
        .where(
            Course.teacher_id == teacher_id,
            Assignment.course_id == task.course_id,
            Assignment.id == task.id,
            Enrollment.class_id == class_id,
        )
        .with_only_columns(Submission.id, Submission.status, Submission.total_score)
    )


def questions(db: Session, task: Assignment, class_id: int, teacher_id: int, group_percent: int):
    # Rank papers before joining answers. RANK keeps ties together at either cutoff.
    ranked = (
        _class_papers(task, class_id, teacher_id)
        .where(Submission.status == "graded")
        .add_columns(
            func.rank().over(order_by=Submission.total_score.desc()).label("high_rank"),
            func.rank().over(order_by=Submission.total_score).label("low_rank"),
            func.count().over().label("size"),
        )
        .subquery()
    )
    high = ranked.c.high_rank * 100 <= ranked.c.size * group_percent
    low = ranked.c.low_rank * 100 <= ranked.c.size * group_percent
    answers = (
        select(
            SubmissionAnswer.question_id,
            SubmissionAnswer.score,
            SubmissionAnswer.is_correct,
            high.label("high"),
            low.label("low"),
        )
        .join(ranked, ranked.c.id == SubmissionAnswer.submission_id)
        .subquery()
    )
    a = answers.c
    return db.execute(
        select(
            Question.id.label("question_id"),
            Question.position,
            Question.knowledge_point,
            Question.max_score,
            func.count(a.score).label("answer_count"),
            func.avg(a.score).label("avg_score"),
            func.count().filter(a.is_correct).label("correct_count"),
            func.count().filter(a.high).label("high_count"),
            func.count().filter(a.low).label("low_count"),
            func.count().filter(a.high, a.is_correct).label("high_correct"),
            func.count().filter(a.low, a.is_correct).label("low_correct"),
        )
        .outerjoin(answers, a.question_id == Question.id)
        .where(Question.assignment_id == task.id)
        .group_by(Question.id)
        .order_by(Question.position)
    ).all()


def _point_columns():
    return (
        Question.knowledge_point,
        func.count(SubmissionAnswer.score).label("answer_count"),
        func.count().filter(SubmissionAnswer.is_correct).label("correct_count"),
    )


def personal(db: Session, course_id: int, student_id: int):
    # Both aggregates read the same set of published papers, even during publication.
    task_fields = (
        Assignment.id.label("assignment_id"),
        Assignment.title,
        Assignment.type,
        Assignment.starts_at,
        Submission.total_score,
    )
    return db.execute(
        published_query(student_id)
        .where(Assignment.course_id == course_id)
        .join(SubmissionAnswer, SubmissionAnswer.submission_id == Submission.id)
        .join(Question, Question.id == SubmissionAnswer.question_id)
        .with_only_columns(
            *task_fields, func.sum(Question.max_score).label("max_score"), *_point_columns()
        )
        .group_by(func.grouping_sets(tuple_(*task_fields), tuple_(Question.knowledge_point)))
        .order_by(Assignment.starts_at, Assignment.id, Question.knowledge_point)
    ).all()


def class_results(db: Session, task: Assignment, class_id: int, teacher_id: int):
    maximum = (
        select(func.sum(Question.max_score))
        .where(Question.assignment_id == task.id)
        .scalar_subquery()
    )
    papers = (
        _class_papers(task, class_id, teacher_id)
        .add_columns(maximum.label("max_score"))
        .cte("papers")
    )
    p = papers.c
    graded = p.status == "graded"
    # Keep one row per student for these counts. Compare exact NUMERIC products.
    summary = (
        select(
            func.count().label("required_count"),
            func.count().filter(p.id.is_(None)).label("missing_count"),
            func.count().filter(p.status == "submitted").label("pending_count"),
            func.count().filter(graded).label("graded_count"),
            func.avg(p.total_score).filter(graded).label("avg_score"),
            *(
                func.count()
                .filter(graded, p.total_score * 100 < p.max_score * limit)
                .label(f"below_{limit}")
                for limit in (60, 70, 80, 90)
            ),
        )
        .select_from(papers)
        .subquery()
    )
    points = (
        select(*_point_columns())
        .select_from(papers)
        .join(SubmissionAnswer, SubmissionAnswer.submission_id == p.id)
        .join(Question, Question.id == SubmissionAnswer.question_id)
        .where(graded)
        .group_by(Question.knowledge_point)
        .subquery()
    )
    # The summary survives even if there are no graded answers to rank.
    return db.execute(select(summary, points).outerjoin(points, true())).all()
