"""Bootstrap only the full profile's demo database before accepting traffic."""

import os
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.core.config import AuthSettings, DEMO_DATABASE, Settings


def prepare_database() -> None:
    settings = Settings()
    url = settings.sqlalchemy_url
    if settings.app_env != "development" or url.database != DEMO_DATABASE:
        raise SystemExit("Full profile requires the exam_demo database.")
    # PostgreSQL requires CREATE DATABASE outside a transaction.
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": DEMO_DATABASE}
        )
        if not exists:
            conn.exec_driver_sql("CREATE DATABASE exam_demo")
    admin.dispose()

    engine = create_engine(url)
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
        version = conn.scalar(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'"))
        if not version:
            raise SystemExit("Missing vector extension in exam_demo.")
        print(f"{DEMO_DATABASE}: vector {version}")
    engine.dispose()
    command.upgrade(Config("alembic.ini"), "head")


if __name__ == "__main__":
    AuthSettings()
    prepare_database()
    os.execv(
        sys.executable,
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"],
    )
