from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Class, User


def find_class(db: Session, code: str) -> Class | None:
    return db.scalar(select(Class).where(Class.code == code))


def get_class(db: Session, class_id: int) -> Class | None:
    return db.get(Class, class_id)


def insert_class(db: Session, code: str, name: str) -> Class:
    group = Class(code=code, name=name)
    db.add(group)
    db.flush()
    return group


def find_user(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username))


def get_user(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def lock_user(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id, with_for_update=True, populate_existing=True)


def list_accounts(db: Session, search: str, role: str | None, page: int, size: int):
    query = select(User, Class).outerjoin(Class)
    if role:
        query = query.where(User.role == role)
    if search:
        query = query.where(
            or_(
                *(
                    column.icontains(search, autoescape=True)
                    for column in (User.username, User.name, Class.name, Class.code)
                )
            )
        )
    total = db.scalar(query.with_only_columns(func.count()).select_from(User))
    rows = db.execute(query.order_by(User.id).offset((page - 1) * size).limit(size))
    return total, rows


def insert_user(
    db: Session,
    *,
    username: str,
    name: str,
    password_hash: str,
    role: str,
    class_id: int | None,
) -> User | None:
    """Let PostgreSQL arbitrate concurrent registrations of the same username."""
    statement = (
        insert(User)
        .values(
            username=username,
            name=name,
            password_hash=password_hash,
            role=role,
            class_id=class_id,
        )
        .on_conflict_do_nothing(index_elements=[User.username])
        .returning(User)
    )
    return db.scalar(statement)
