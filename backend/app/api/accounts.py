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
from app.schemas.courses import ClassInfo, ResourceId
from app.services import auth, courses

router = APIRouter(prefix="/admin", tags=["账号管理"])


@router.get("/classes", summary="查询学生可选班级")
def classes(db: Database, admin: Admin) -> list[ClassInfo]:
    return courses.classes(db)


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
