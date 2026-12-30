from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import CurrentUser, Database
from app.schemas.auth import (
    ErrorResponse,
    PasswordChange,
    StudentRegistration,
    TokenResponse,
    UserProfile,
)
from app.services import auth

router = APIRouter(prefix="/auth", tags=["账号与身份"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    summary="学生凭班级代码注册",
    responses={400: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def register(data: StudentRegistration, db: Database) -> UserProfile:
    return auth.register_student(db, data)


@router.post("/login", summary="使用账号和密码登录", responses={401: {"model": ErrorResponse}})
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], db: Database, response: Response
) -> TokenResponse:
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=auth.login(db, form.username, form.password))


@router.get("/me", summary="读取当前用户和所属班级", responses={401: {"model": ErrorResponse}})
def me(db: Database, user: CurrentUser) -> UserProfile:
    return auth.profile(db, user)


@router.post(
    "/password",
    status_code=204,
    summary="修改本人密码并退出所有会话",
    responses={400: {"model": ErrorResponse}, 401: {"model": ErrorResponse}},
)
def change_password(data: PasswordChange, db: Database, user: CurrentUser) -> None:
    auth.change_password(db, user, data)
