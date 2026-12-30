from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import Admin, Database
from app.schemas.auth import (
    AccountCreate,
    AccountPage,
    AccountUpdate,
    NewPassword,
    Role,
    UserProfile,
)
from app.schemas.courses import (
    ClassCreate,
    ClassInfo,
    ClassOverview,
    ClassRename,
    CourseInfo,
    ResourceId,
    RosterChange,
    RosterStudent,
)
from app.services import auth, courses

router = APIRouter(prefix="/admin", tags=["账号管理"])


@router.get("/classes", summary="查看班级、学生人数和开课数")
def classes(db: Database, admin: Admin) -> list[ClassOverview]:
    return courses.class_overview(db)


@router.post("/classes", status_code=201, summary="新建班级")
def create_class(data: ClassCreate, db: Database, admin: Admin) -> ClassInfo:
    return courses.create_class(db, data)


@router.patch("/classes/{id}", summary="修改班级名称")
def rename_class(id: ResourceId, data: ClassRename, db: Database, admin: Admin) -> ClassInfo:
    return courses.rename_class(db, id, data)


@router.delete("/classes/{id}", status_code=204, summary="删除未使用的班级")
def delete_class(id: ResourceId, db: Database, admin: Admin) -> None:
    courses.delete_class(db, id)


@router.get("/courses", summary="查询全部课程及开课班级")
def all_courses(db: Database, admin: Admin) -> list[CourseInfo]:
    return courses.list_courses(db, admin)


@router.get("/courses/{id}/students", summary="查看开课范围内学生的选课状态")
def roster(id: ResourceId, db: Database, admin: Admin) -> list[RosterStudent]:
    return courses.roster(db, id)


@router.post(
    "/courses/{id}/students/{student_id}", status_code=204, summary="补选、退课或恢复选课"
)
def change_roster(
    id: ResourceId, student_id: ResourceId, data: RosterChange, db: Database, admin: Admin
) -> None:
    courses.change_roster(db, id, student_id, data)


@router.get("/accounts", summary="按账号、姓名、班级和角色查询")
def accounts(
    db: Database,
    admin: Admin,
    search: Annotated[str, Query(max_length=100, pattern=r"^[^\x00]*$")] = "",
    role: Role | None = None,
    page: ResourceId = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AccountPage:
    return auth.list_accounts(db, search, role, page, size)


@router.post("/accounts", status_code=201, summary="新建师生账号")
def create_account(data: AccountCreate, db: Database, admin: Admin) -> UserProfile:
    return auth.create_account(db, data)


@router.patch("/accounts/{id}", status_code=204, summary="更正姓名或停启用账号")
def update_account(id: ResourceId, data: AccountUpdate, db: Database, admin: Admin) -> None:
    auth.update_account(db, id, data)


@router.post("/accounts/{id}/password", status_code=204, summary="重置师生临时密码")
def reset_password(id: ResourceId, data: NewPassword, db: Database, admin: Admin) -> None:
    auth.reset_password(db, id, data)
