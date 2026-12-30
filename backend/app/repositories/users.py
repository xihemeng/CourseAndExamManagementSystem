from sqlalchemy import select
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


def insert_user(
    db: Session, *, username: str, name: str, password_hash: str, role: str, class_id: int | None
) -> User | None:
    """Let PostgreSQL arbitrate concurrent registrations of the same username."""
    statement = (
        insert(User)
        .values(
            username=username, name=name, password_hash=password_hash, role=role, class_id=class_id
        )
        .on_conflict_do_nothing(index_elements=[User.username])
        .returning(User)
    )
    return db.scalar(statement)
