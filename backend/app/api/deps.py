from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.api import API_PREFIX
from app.core.errors import Forbidden, Unauthorized
from app.db.session import SessionLocal
from app.models import User
from app.services import auth

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{API_PREFIX}/auth/login", auto_error=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db


Database = Annotated[Session, Depends(get_db)]


def get_current_user(db: Database, token: Annotated[str | None, Depends(oauth2_scheme)]) -> User:
    if not token:
        raise Unauthorized("请先登录")
    return auth.current_user(db, token)


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(*roles: str) -> Callable[[User], User]:
    def check(user: CurrentUser) -> User:
        if user.must_change_password:
            raise Forbidden("请先修改初始密码")
        if user.role not in roles:
            raise Forbidden("当前角色无权访问")
        return user

    return check


Teacher = Annotated[User, Depends(require_role("teacher"))]
Admin = Annotated[User, Depends(require_role("admin"))]
Student = Annotated[User, Depends(require_role("student"))]
Participant = Annotated[User, Depends(require_role("teacher", "student"))]
