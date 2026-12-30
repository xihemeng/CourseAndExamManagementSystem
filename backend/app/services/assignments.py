from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.errors import Conflict, Forbidden, InvalidInput, NotFound
from app.models import Assignment, Enrollment, Question, User
from app.repositories import assignments as repo
from app.repositories import courses as course_repo
from app.repositories import submissions as paper_repo
from app.schemas.assignments import (
    AssignmentCreate,
    AssignmentDetail,
    AssignmentInfo,
    AssignmentUpdate,
    QuestionInput,
    TaskStatus,
    TaskType,
)
from app.services import common, courses


def deadline(task: Assignment) -> datetime:
    return min(task.ends_at, task.closed_at) if task.closed_at else task.ends_at


def status_at(task: Assignment, now: datetime) -> TaskStatus:
    if task.published_at is None:
        return "draft"
    if now < task.starts_at:
        return "scheduled"
    if now < deadline(task):
        return "active"
    return "closed"


def get_task(db: Session, task_id: int, lock: repo.Lock | None = None) -> Assignment:
    task = repo.get(db, task_id, lock)
    if task is None:
        raise NotFound("任务不存在")
    return task


def owned_task(
    db: Session, teacher: User, task_id: int, lock: repo.Lock | None = None
) -> Assignment:
    task = get_task(db, task_id, lock)
    courses.owned_course(db, teacher, task.course_id)
    return task


def owned_class_task(
    db: Session, teacher: User, task_id: int, class_id: int | None
) -> Assignment:
    task = owned_task(db, teacher, task_id)
    courses.check_class(db, task.course_id, class_id)
    if class_id is not None and task.target_class_id not in (None, class_id):
        raise Forbidden("该任务不面向指定班级")
    return task


def check_student(
    db: Session, student: User, task: Assignment, *, lock: bool = False
) -> Enrollment:
    row = course_repo.enrollment(db, task.course_id, student.id, lock=lock)
    if (
        task.published_at is None
        or row is None
        or task.target_class_id not in (None, row.class_id)
    ):
        raise Forbidden("无权访问该任务")
    return row


def _info(
    task: Assignment,
    now: datetime,
    max_score: Decimal | None,
    enrollment: Enrollment | None = None,
    submitted: str | None = None,
) -> AssignmentInfo:
    if enrollment is not None and submitted is None:
        end = deadline(task)
        required = enrollment.enrolled_at < end and not any(
            end in gap for gap in enrollment.absences
        )
        submitted = "missing" if required else "not_required"
    return AssignmentInfo(
        id=task.id,
        course_id=task.course_id,
        target_class_id=task.target_class_id,
        type=task.type,
        title=task.title,
        starts_at=task.starts_at,
        ends_at=task.ends_at,
        effective_ends_at=deadline(task),
        published_at=task.published_at,
        closed_at=task.closed_at,
        grades_published_at=task.grades_published_at,
        status=status_at(task, now),
        max_score=max_score or 0,
        submission_status=submitted,
    )


def list_tasks(
    db: Session,
    user: User,
    course_id: int | None,
    kind: TaskType | None,
    status: TaskStatus | None,
) -> list[AssignmentInfo]:
    now = common.now()
    return [
        _info(task, now, points, *student_fields)
        for task, points, *student_fields in repo.visible_tasks(db, user, course_id, kind)
        if status is None or status_at(task, now) == status
    ]


def _detail(
    db: Session, task: Assignment, student: User | None = None, now: datetime | None = None
) -> AssignmentDetail:
    enrollment = submitted = None
    if student is not None:
        enrollment = check_student(db, student, task)
        paper = paper_repo.for_student(db, task.id, student.id)
        submitted = paper.status if paper else None
    items = repo.questions(db, task.id)
    points = sum((q.max_score for q in items), Decimal(0))
    info = _info(task, now or common.now(), points, enrollment, submitted)
    if student is not None and info.status == "scheduled":
        items = []
    return AssignmentDetail(**info.model_dump(), questions=items)


def detail(db: Session, user: User, task_id: int) -> AssignmentDetail:
    if user.role == "teacher":
        return _detail(db, owned_task(db, user, task_id))
    return _detail(db, get_task(db, task_id), user)


def _save(
    db: Session, teacher: User, task: Assignment, questions: list[QuestionInput] | None
) -> AssignmentDetail:
    if task.starts_at >= task.ends_at:
        raise InvalidInput("开始时间必须早于截止时间")
    # A draft may have a new course or target. Check both before the first flush.
    with db.no_autoflush:
        courses.owned_course(db, teacher, task.course_id)
        courses.check_class(db, task.course_id, task.target_class_id)
    items = None
    if questions is not None:
        if len({q.position for q in questions}) != len(questions):
            raise InvalidInput("同一任务内的题号不能重复")
        if sum(q.max_score for q in questions) >= 10**10:
            raise InvalidInput("任务满分超出总分存储范围")
        items = [Question(**q.model_dump()) for q in questions]
    repo.save(db, task, items)
    return _detail(db, task)


def create(db: Session, teacher: User, data: AssignmentCreate) -> AssignmentDetail:
    with common.transaction(db):
        task = Assignment(**data.model_dump(exclude={"questions"}))
        return _save(db, teacher, task, data.questions)


def update(
    db: Session, teacher: User, task_id: int, data: AssignmentUpdate
) -> AssignmentDetail:
    with common.transaction(db):
        task = owned_task(db, teacher, task_id, "update")
        if task.published_at is not None:
            raise Conflict("已发布的任务不可修改")
        for key, value in data.model_dump(exclude_unset=True, exclude={"questions"}).items():
            setattr(task, key, value)
        return _save(db, teacher, task, data.questions)


def publish(db: Session, teacher: User, task_id: int) -> AssignmentDetail:
    with common.transaction(db):
        task = owned_task(db, teacher, task_id, "update")
        now = common.now()
        if task.published_at is not None or now >= task.ends_at:
            raise Conflict("只能发布未过截止时间的草稿")
        if not repo.questions(db, task.id):
            raise Conflict("请至少添加一道题再发布")
        task.published_at = now
        return _detail(db, task, now=now)


def close(db: Session, teacher: User, task_id: int) -> AssignmentDetail:
    with common.transaction(db):
        task = owned_task(db, teacher, task_id, "update")
        now = common.now()
        if status_at(task, now) != "active":
            raise Conflict("只能提前结束进行中的任务")
        task.closed_at = now
        return _detail(db, task, now=now)
