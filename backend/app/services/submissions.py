from pathlib import Path
from typing import BinaryIO

from sqlalchemy.orm import Session

from app.core.errors import Conflict, Forbidden, InvalidInput, NotFound
from app.models import Assignment, Question, Submission, SubmissionAnswer, User
from app.repositories import assignments as task_repo
from app.repositories import submissions as repo
from app.schemas.submissions import (
    AnswerInfo,
    AnswerInput,
    GradeEntry,
    ScoreInput,
    StudentGrade,
    SubmissionInfo,
)
from app.services import assignments, attachments, common, courses


def _answer(answer: SubmissionAnswer, question: Question, visible: bool) -> AnswerInfo:
    return AnswerInfo(
        question_id=question.id,
        position=question.position,
        content=question.content,
        knowledge_point=question.knowledge_point,
        max_score=question.max_score,
        answer_text=answer.answer_text,
        score=answer.score if visible else None,
        is_correct=answer.is_correct if visible else None,
    )


def _detail(db: Session, paper: Submission, *, visible: bool) -> SubmissionInfo:
    return SubmissionInfo(
        id=paper.id,
        assignment_id=paper.assignment_id,
        student_id=paper.student_id,
        status=paper.status,
        submitted_at=paper.submitted_at,
        has_attachment=paper.file_path is not None,
        file_name=paper.file_name,
        total_score=paper.total_score if visible else None,
        graded_at=paper.graded_at if visible else None,
        answers=[_answer(a, q, visible) for a, q in repo.answers(db, paper.id)],
    )


def _check_questions(items: list[AnswerInput] | list[ScoreInput], expected: set[int]) -> None:
    received = {item.question_id for item in items}
    if len(received) != len(items) or received != expected:
        raise InvalidInput("请按本任务的题目 ID 逐题提交，不可重复、遗漏或混用其他任务的题目")


def submit(
    db: Session,
    student: User,
    task_id: int,
    answers: list[AnswerInput],
    confirmed: bool,
    file: BinaryIO | None,
    file_name: str | None = None,
) -> SubmissionInfo:
    new_file = old_file = None
    try:
        with common.transaction(db):
            # SHARE allows different students to work in parallel. The enrollment
            # row serializes retries by this student even before a paper exists.
            task = assignments.get_task(db, task_id, "share")
            assignments.check_student(db, student, task, lock=True)
            now = common.now()
            if assignments.status_at(task, now) != "active":
                raise Conflict("当前不在提交时段内")
            paper = repo.for_student(db, task.id, student.id)
            if task.type == "test":
                if paper:
                    raise Conflict("测试已交卷，不能重复提交")
                if file is not None:
                    raise InvalidInput("测试不接受附件")
                if not confirmed:
                    raise InvalidInput("请确认交卷，提交后不能修改")
            _check_questions(answers, {q.id for q in task_repo.questions(db, task.id)})
            if paper is None:
                paper = Submission(assignment_id=task.id, student_id=student.id)
            old_file = paper.file_path
            new_file = attachments.store(file) if file is not None else None
            paper.submitted_at = now
            paper.file_path = new_file
            paper.file_name = attachments.safe_name(file_name) if new_file else None
            repo.save_answers(db, paper, {a.question_id: a.answer_text for a in answers})
            result = _detail(db, paper, visible=False)
    except Exception:
        if new_file:
            attachments.discard(new_file)
        raise
    if old_file:
        attachments.discard(old_file)
    return result


def mine(db: Session, student: User, task_id: int) -> SubmissionInfo:
    task = assignments.get_task(db, task_id)
    assignments.check_student(db, student, task)
    paper = repo.for_student(db, task.id, student.id)
    if paper is None:
        raise NotFound("尚未提交")
    return _detail(db, paper, visible=task.grades_published_at is not None)


def _get_paper(db: Session, paper_id: int, *, lock: bool = False) -> Submission:
    paper = repo.get(db, paper_id, lock=lock)
    if paper is None:
        raise NotFound("答卷不存在")
    return paper


def detail(db: Session, teacher: User, paper_id: int) -> SubmissionInfo:
    paper = _get_paper(db, paper_id)
    assignments.owned_task(db, teacher, paper.assignment_id)
    return _detail(db, paper, visible=True)


def attachment(db: Session, user: User, paper_id: int) -> tuple[Path, str]:
    paper = _get_paper(db, paper_id)
    if user.role == "teacher":
        assignments.owned_task(db, user, paper.assignment_id)
    else:
        if paper.student_id != user.id:
            raise Forbidden("只能下载本人提交的附件")
        task = assignments.get_task(db, paper.assignment_id)
        assignments.check_student(db, user, task)
    return attachments.download(paper.file_path), paper.file_name or f"submission-{paper.id}.bin"


def roster(
    db: Session, teacher: User, task_id: int, class_id: int | None
) -> list[GradeEntry]:
    task = assignments.owned_class_task(db, teacher, task_id, class_id)
    return [
        GradeEntry(
            **courses.student_info(row, student).model_dump(),
            status=paper.status if paper else "missing",
            submission_id=paper.id if paper else None,
            submitted_at=paper.submitted_at if paper else None,
            has_attachment=paper is not None and paper.file_path is not None,
            total_score=paper.total_score if paper else None,
            graded_at=paper.graded_at if paper else None,
        )
        for row, student, paper in repo.roster(db, task, class_id)
    ]


def _require_closed(task: Assignment) -> None:
    if assignments.status_at(task, common.now()) != "closed":
        raise Conflict("请在任务结束后批改或公布成绩")
    if task.grades_published_at is not None:
        raise Conflict("成绩已公布并锁定")


def grade(
    db: Session, teacher: User, paper_id: int, scores: list[ScoreInput]
) -> SubmissionInfo:
    with common.transaction(db):
        task_id = repo.task_id(db, paper_id)
        if task_id is None:
            raise NotFound("答卷不存在")
        task = assignments.owned_task(db, teacher, task_id, "share")
        _require_closed(task)
        paper = _get_paper(db, paper_id, lock=True)
        rows = repo.answers(db, paper.id)
        _check_questions(scores, {question.id for _, question in rows})
        points = {item.question_id: item.score for item in scores}
        for answer, question in rows:
            score = points[question.id]
            if score > question.max_score:
                raise InvalidInput(f"第 {question.position} 题得分不能超过满分")
            if score and not answer.answer_text.strip():
                raise InvalidInput(f"第 {question.position} 题为空题，只可评零分")
            answer.score = score
            answer.is_correct = score == question.max_score
        paper.total_score = repo.sum_scores(db, paper.id)
        paper.graded_at = common.now()
        paper.status = "graded"
        return _detail(db, paper, visible=True)


def publish_grades(db: Session, teacher: User, task_id: int) -> None:
    with common.transaction(db):
        task = assignments.owned_task(db, teacher, task_id, "update")
        _require_closed(task)
        total, pending = repo.grading_counts(db, task.id)
        if total == 0:
            raise Conflict("没有已提交的答卷")
        if pending:
            raise Conflict(f"还有 {pending} 份答卷未批改")
        task.grades_published_at = common.now()


def grades(db: Session, student: User) -> list[StudentGrade]:
    result = {}
    for task, paper, answer, question, max_score in repo.published_grades(db, student.id):
        if paper.id not in result:
            result[paper.id] = StudentGrade(
                submission_id=paper.id,
                course_id=task.course_id,
                assignment_id=task.id,
                title=task.title,
                type=task.type,
                grades_published_at=task.grades_published_at,
                total_score=paper.total_score,
                max_score=max_score,
                answers=[],
            )
        result[paper.id].answers.append(_answer(answer, question, True))
    return list(result.values())
