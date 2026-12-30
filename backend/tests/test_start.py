"""The full-profile entry point must never migrate development or test data."""

import pytest

from scripts import start


@pytest.mark.parametrize("env", ["development", "test"])
def test_full_start_rejects_non_demo_target(monkeypatch, env):
    monkeypatch.setenv("APP_ENV", env)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://db/exam")
    monkeypatch.setenv("TEST_DATABASE_URL", "postgresql+psycopg://db/exam_test")
    monkeypatch.setattr(start, "create_engine", lambda *a, **kw: pytest.fail("unexpected DB access"))
    with pytest.raises(SystemExit, match="exam_demo"):
        start.prepare_database()
