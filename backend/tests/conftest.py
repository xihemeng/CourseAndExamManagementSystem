import os
import secrets
from collections.abc import Iterator

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

# Set this before test collection can import app.db.session and create its engine.
os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET"] = secrets.token_hex(32)
os.environ["JWT_EXPIRE_MINUTES"] = "60"


@pytest.fixture
def credentials():
    from app.core.config import SeedSettings

    def build(password):
        return SeedSettings(
            _env_file=None,
            seed_password=password,
            seed_admin_password="initial-admin-test",
            seed_teacher1_password="initial-teacher1-test",
            seed_teacher2_password="initial-teacher2-test",
        )

    return build


@pytest.fixture
def db_session() -> Iterator[Session]:
    from app.core.config import Settings
    from app.db.session import SessionLocal, engine

    target = Settings(app_env="test").sqlalchemy_url
    if engine.url != target:
        pytest.fail("The engine was not configured for TEST_DATABASE_URL")

    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            if connection.scalar(text("SELECT current_database()")) != target.database:
                pytest.fail("Connected to an unexpected database")
            with SessionLocal(bind=connection, join_transaction_mode="create_savepoint") as session:
                yield session
        finally:
            transaction.rollback()
