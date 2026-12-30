from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from sqlalchemy.orm import Session


def now() -> datetime:
    return datetime.now(UTC)


@contextmanager
def transaction(db: Session) -> Iterator[None]:
    """The current-user lookup already started this request's transaction."""
    try:
        yield
        db.commit()
    except Exception:
        db.rollback()
        raise
