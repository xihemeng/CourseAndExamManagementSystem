from fastapi import APIRouter

from app.api.deps import Database, Participant, Teacher
from app.schemas.assignments import (
    AssignmentCreate,
    AssignmentDetail,
    AssignmentInfo,
    AssignmentUpdate,
    TaskStatus,
    TaskType,
)
from app.schemas.courses import ResourceId
from app.services import assignments

router = APIRouter(prefix="/assignments", tags=["作业与测试"])


@router.post("", status_code=201, summary="新建作业或测试草稿")
def create(data: AssignmentCreate, db: Database, teacher: Teacher) -> AssignmentDetail:
    return assignments.create(db, teacher, data)


@router.patch("/{id}", summary="编辑草稿，可完整替换题目")
def update(
    id: ResourceId, data: AssignmentUpdate, db: Database, teacher: Teacher
) -> AssignmentDetail:
    return assignments.update(db, teacher, id, data)


@router.post("/{id}/publish", summary="发布任务并锁定题目和受众")
def publish(id: ResourceId, db: Database, teacher: Teacher) -> AssignmentDetail:
    return assignments.publish(db, teacher, id)


@router.get("", summary="按课程、类型和当前状态筛选任务")
def list_tasks(
    db: Database,
    user: Participant,
    course_id: ResourceId | None = None,
    type: TaskType | None = None,
    status: TaskStatus | None = None,
) -> list[AssignmentInfo]:
    return assignments.list_tasks(db, user, course_id, type, status)


@router.get("/{id}", summary="查看任务安排和已开放的试题")
def detail(id: ResourceId, db: Database, user: Participant) -> AssignmentDetail:
    return assignments.detail(db, user, id)


@router.post("/{id}/close", summary="任课教师提前结束进行中的任务")
def close(id: ResourceId, db: Database, teacher: Teacher) -> AssignmentDetail:
    return assignments.close(db, teacher, id)
