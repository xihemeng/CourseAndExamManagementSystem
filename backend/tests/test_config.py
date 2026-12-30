"""Configuration checks run without a database or a local .env."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings

DEVELOPMENT = "postgresql+psycopg://exam@localhost:5432/exam"
TEST = "postgresql+psycopg://exam@localhost:5432/exam_test"


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv("DATABASE_URL", DEVELOPMENT)
    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)


def test_development_is_default():
    assert Settings(_env_file=None).sqlalchemy_url.database == "exam"
    assert Settings.model_config["env_file"] == Path(__file__).resolve().parents[2] / ".env"


def test_environment_overrides_file(tmp_path, monkeypatch):
    config = tmp_path / ".env"
    config.write_text(f"APP_ENV=test\nTEST_DATABASE_URL={TEST}\nREDIS_URL=unused\n")
    assert Settings(_env_file=config).sqlalchemy_url.database == "exam_test"
    monkeypatch.setenv("TEST_DATABASE_URL", "postgresql+psycopg://localhost/ci_test")
    assert Settings(_env_file=config).sqlalchemy_url.database == "ci_test"


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        "invalid",
        "postgresql+psycopg://localhost",
        DEVELOPMENT,
        "postgresql+psycopg://other@127.0.0.1/exam?sslmode=prefer",
        "postgresql+psycopg://exam@localhost:5432/exam_demo",
        TEST + "?dbname=exam",
        TEST + "?service=development",
    ],
)
def test_unsafe_test_target_is_rejected(monkeypatch, url):
    monkeypatch.setenv("APP_ENV", "test")
    if url is not None:
        monkeypatch.setenv("TEST_DATABASE_URL", url)
    with pytest.raises(ValueError, match="TEST_DATABASE_URL"):
        _ = Settings(_env_file=None).sqlalchemy_url


def test_unknown_environment_does_not_select_development(monkeypatch):
    monkeypatch.setenv("APP_ENV", "tset")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
