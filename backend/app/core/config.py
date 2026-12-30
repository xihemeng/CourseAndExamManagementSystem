from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

ROOT = Path(__file__).resolve().parents[3]
DEMO_DATABASE = "exam_demo"


def _postgres_url(value: SecretStr | None, name: str) -> URL:
    if not value or not value.get_secret_value().strip():
        raise ValueError(f"{name} is required")
    try:
        url = make_url(value.get_secret_value())
    except (ArgumentError, ValueError):
        raise ValueError(f"Invalid {name}") from None
    if url.drivername != "postgresql+psycopg" or not url.database:
        raise ValueError(f"{name} must specify a postgresql+psycopg database")
    # The database checked below must be the one psycopg receives.
    if {"dbname", "database", "service"} & url.query.keys():
        raise ValueError(f"{name} cannot override the database via query parameters")
    return url


class ProjectSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_env: Literal["development", "test"] = "development"


class AuthSettings(ProjectSettings):
    jwt_secret: SecretStr = Field(min_length=32)
    jwt_expire_minutes: int = Field(default=60, gt=0)


class SeedSettings(ProjectSettings):
    seed_password: SecretStr
    seed_admin_password: SecretStr
    seed_teacher1_password: SecretStr
    seed_teacher2_password: SecretStr

    @model_validator(mode="after")
    def distinct_credentials(self):
        values = [self.seed_password.get_secret_value()]
        for username in ("admin", "teacher1", "teacher2"):
            value = self.staff_password(username)
            if len(value.strip()) < 12 or value.strip().casefold() == username:
                raise ValueError("Staff initial passwords must contain at least 12 characters")
            values.append(value)
        if len(set(values)) != len(values) or any(
            not p.strip() or p.startswith("REPLACE_") or "\0" in p or len(p.encode()) > 72
            for p in values
        ):
            raise ValueError("Invalid or shared seed credentials. Check the SEED_* settings.")
        return self

    def staff_password(self, username: str) -> str:
        return {
            "admin": self.seed_admin_password,
            "teacher1": self.seed_teacher1_password,
            "teacher2": self.seed_teacher2_password,
        }[username].get_secret_value()


class Settings(ProjectSettings):
    database_url: SecretStr
    test_database_url: SecretStr | None = None

    @property
    def sqlalchemy_url(self) -> URL:
        development = _postgres_url(self.database_url, "DATABASE_URL")
        if self.app_env == "development":
            return development

        test = _postgres_url(self.test_database_url, "TEST_DATABASE_URL")
        # Different credentials and host aliases can still reach the same database.
        if test.database == development.database:
            raise ValueError("TEST_DATABASE_URL must use a different database name")
        if test.database == DEMO_DATABASE:
            raise ValueError("TEST_DATABASE_URL cannot point to the demo database")
        return test
