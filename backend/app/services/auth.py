from sqlalchemy.orm import Session

from app.core.errors import Unauthorized, UnknownClass, UsernameTaken
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models import Class, User
from app.repositories import users
from app.schemas.auth import StudentRegistration, UserProfile


def _profile(user: User, group: Class | None) -> UserProfile:
    return UserProfile(
        id=user.id,
        username=user.username,
        name=user.name,
        role=user.role,
        class_id=user.class_id,
        class_code=group.code if group else None,
        class_name=group.name if group else None,
    )


def register_student(db: Session, data: StudentRegistration) -> UserProfile:
    with db.begin():
        group = users.find_class(db, data.class_code)
        if group is None:
            raise UnknownClass("班级代码不存在")
        user = users.insert_user(
            db,
            username=data.username,
            name=data.name,
            password_hash=hash_password(data.password.get_secret_value()),
            role="student",
            class_id=group.id,
        )
        if user is None:
            raise UsernameTaken("账号已被注册")
        return _profile(user, group)


def login(db: Session, username: str, password: str) -> str:
    username = username.strip()
    user = users.find_user(db, username) if "\0" not in username and len(username) <= 64 else None
    valid = verify_password(password, user.password_hash if user else None)
    if not valid or user is None:
        raise Unauthorized("账号或密码错误")
    return create_access_token(user.id)


def current_user(db: Session, token: str) -> User:
    user = users.get_user(db, decode_access_token(token))
    if user is None:
        raise Unauthorized("登录凭证无效或已过期")
    return user


def profile(db: Session, user: User) -> UserProfile:
    group = users.get_class(db, user.class_id) if user.class_id is not None else None
    return _profile(user, group)
