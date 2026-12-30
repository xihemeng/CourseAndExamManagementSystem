from itertools import pairwise

from sqlalchemy.orm import Session

from app.core.errors import Forbidden
from app.models import User
from app.repositories import analysis as repo
from app.repositories import courses as course_repo
from app.schemas.analysis import (
    ClassAnalysis,
    KnowledgePointStats,
    QuestionAnalysis,
    ScoreBand,
    StudentAnalysis,
    TrendEntry,
)
from app.services import assignments

GROUP_PERCENT = 27


def _discrimination(row) -> float | None:
    size = row.answer_count * GROUP_PERCENT // 100
    # A tie across a cutoff makes RANK include more than the intended group.
    if size == 0 or row.high_count != size or row.low_count != size:
        return None
    return (row.high_correct - row.low_correct) / size


def questions(
    db: Session, teacher: User, task_id: int, class_id: int
) -> list[QuestionAnalysis]:
    task = assignments.owned_class_task(db, teacher, task_id, class_id)
    return [
        QuestionAnalysis(
            question_id=row.question_id,
            position=row.position,
            knowledge_point=row.knowledge_point,
            max_score=row.max_score,
            answer_count=row.answer_count,
            correct_count=row.correct_count,
            avg_score=row.avg_score,
            correct_rate=row.correct_count / row.answer_count if row.answer_count else None,
            discrimination=_discrimination(row),
        )
        for row in repo.questions(db, task, class_id, teacher.id, GROUP_PERCENT)
    ]


def _point(row) -> KnowledgePointStats:
    return KnowledgePointStats(
        knowledge_point=row.knowledge_point,
        answer_count=row.answer_count,
        correct_count=row.correct_count,
        correct_rate=row.correct_count / row.answer_count,
    )


def personal(db: Session, student: User, course_id: int) -> StudentAnalysis:
    if course_repo.enrollment(db, course_id, student.id) is None:
        raise Forbidden("请先选修该课程")
    points = []
    trend = []
    for row in repo.personal(db, course_id, student.id):
        if row.assignment_id is None:
            points.append(_point(row))
        else:
            trend.append(
                TrendEntry(
                    assignment_id=row.assignment_id,
                    title=row.title,
                    type=row.type,
                    starts_at=row.starts_at,
                    total_score=row.total_score,
                    max_score=row.max_score,
                    score_rate=row.total_score / row.max_score,
                )
            )
    return StudentAnalysis(course_id=course_id, knowledge_points=points, trend=trend)


def class_results(
    db: Session, teacher: User, course_id: int, class_id: int, task_id: int
) -> ClassAnalysis:
    task = assignments.owned_class_task(db, teacher, task_id, class_id)
    if task.course_id != course_id:
        raise Forbidden("该任务不属于指定课程")
    rows = repo.class_results(db, task, class_id, teacher.id)
    summary = rows[0]
    points = [_point(r) for r in rows if r.knowledge_point is not None]
    points.sort(key=lambda p: (p.correct_rate, p.knowledge_point))
    cumulative = [
        0, summary.below_60, summary.below_70, summary.below_80, summary.below_90,
        summary.graded_count,
    ]
    bands = ["[0,60)", "[60,70)", "[70,80)", "[80,90)", "[90,100]"]
    return ClassAnalysis(
        course_id=course_id,
        class_id=class_id,
        assignment_id=task_id,
        required_count=summary.required_count,
        missing_count=summary.missing_count,
        pending_count=summary.pending_count,
        graded_count=summary.graded_count,
        avg_score=summary.avg_score,
        score_distribution=[
            ScoreBand(range=band, count=end - start)
            for band, (start, end) in zip(bands, pairwise(cumulative), strict=True)
        ],
        weak_knowledge_points=points[:5],
    )
