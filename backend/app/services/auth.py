from sqlalchemy.orm import Session

from app.core.errors import (
    Forbidden,
    InvalidInput,
    NotFound,
    Unauthorized,
    UnknownClass,
    UsernameTaken,
)
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models import Class, User
from app.repositories import users
from app.schemas.auth import (
    AccountCreate,
    AccountInfo,
    AccountPage,
    AccountUpdate,
    NewPassword,
    PasswordChange,
    StudentRegistration,
    UserProfile,
)
from app.services.common import transaction


def _profile(user: User, group: Class | None) -> UserProfile:
    return UserProfile(
        id=user.id,
        username=user.username,
        name=user.name,
        role=user.role,
        must_change_password=user.must_change_password,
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
    user = (
        users.find_user(db, username) if "\0" not in username and len(username) <= 64 else None
    )
    valid = verify_password(password, user.password_hash if user else None)
    if not valid or user is None or not user.is_active:
        raise Unauthorized("账号或密码错误")
    return create_access_token(user.id, user.session_version)


def current_user(db: Session, token: str) -> User:
    user_id, version = decode_access_token(token)
    user = users.get_user(db, user_id)
    if user is None or not user.is_active or version != user.session_version:
        raise Unauthorized("登录凭证无效或已过期")
    return user


def profile(db: Session, user: User) -> UserProfile:
    group = users.get_class(db, user.class_id) if user.class_id is not None else None
    return _profile(user, group)


def _new_hash(username: str, data: NewPassword) -> str:
    password = data.new_password.get_secret_value()
    if password.strip().casefold() == username.casefold():
        raise InvalidInput("密码不能与账号相同")
    return hash_password(password)


def _replace_password(user: User, data: NewPassword, *, temporary: bool) -> None:
    if verify_password(data.new_password.get_secret_value(), user.password_hash):
        raise InvalidInput("新密码不能与当前密码相同")
    user.password_hash = _new_hash(user.username, data)
    user.must_change_password = temporary
    user.session_version += 1


def change_password(db: Session, user: User, data: PasswordChange) -> None:
    with transaction(db):
        version = user.session_version
        locked = users.lock_user(db, user.id)
        if locked is None or not locked.is_active or locked.session_version != version:
            raise Unauthorized("请重新登录")
        if not verify_password(data.current_password.get_secret_value(), locked.password_hash):
            raise InvalidInput("当前密码不正确")
        _replace_password(locked, data, temporary=False)


def list_accounts(
    db: Session, search: str, role: str | None, page: int, size: int
) -> AccountPage:
    total, rows = users.list_accounts(db, search.strip(), role, page, size)
    return AccountPage(
        total=total,
        items=[
            AccountInfo(**_profile(user, group).model_dump(), is_active=user.is_active)
            for user, group in rows
        ],
    )


def create_account(db: Session, data: AccountCreate) -> UserProfile:
    with transaction(db):
        if data.class_id and users.get_class(db, data.class_id) is None:
            raise UnknownClass("班级不存在")
        user = users.insert_user(
            db,
            username=data.username,
            name=data.name,
            role=data.role,
            class_id=data.class_id,
            password_hash=_new_hash(data.username, data),
        )
        if user is None:
            raise UsernameTaken("账号已被注册")
        user.must_change_password = True
        return profile(db, user)


def _managed_user(db: Session, user_id: int) -> User:
    user = users.lock_user(db, user_id)
    if user is None:
        raise NotFound("账号不存在")
    if user.role == "admin":
        raise Forbidden("不能通过账号管理修改管理员账号")
    return user


def update_account(db: Session, user_id: int, data: AccountUpdate) -> None:
    with transaction(db):
        user = _managed_user(db, user_id)
        if data.name is not None:
            user.name = data.name
        if data.is_active is not None and user.is_active != data.is_active:
            user.is_active = data.is_active
            user.session_version += 1


def reset_password(db: Session, user_id: int, data: NewPassword) -> None:
    with transaction(db):
        _replace_password(_managed_user(db, user_id), data, temporary=True)
