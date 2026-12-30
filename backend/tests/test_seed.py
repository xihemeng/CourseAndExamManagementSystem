import pytest
from sqlalchemy import func, select

from app.core.security import verify_password
from app.models import Class, Course, Submission, User
from scripts.seed import main, seed_base


def test_seed_cli_refuses_test_database(monkeypatch):
    monkeypatch.setattr("sys.argv", ["scripts.seed", "--base"])
    with pytest.raises(SystemExit, match="only for development"):
        main()


def test_base_is_repeatable_and_does_not_reset_passwords(db_session):
    assert seed_base(db_session, "test-password") == (2, 5)
    assert seed_base(db_session, "another-password") == (0, 0)
    accounts = db_session.scalars(select(User).order_by(User.username)).all()
    assert [row.role for row in accounts] == ["admin", "student", "student", "teacher", "teacher"]
    assert [db_session.get(Class, row.class_id).code for row in accounts if row.class_id] == [
        "C01",
        "C02",
    ]
    assert len({row.password_hash for row in accounts}) == 5
    assert verify_password("test-password", accounts[0].password_hash)
    assert db_session.scalar(select(func.count()).select_from(Course)) == 0
    assert db_session.scalar(select(func.count()).select_from(Submission)) == 0


def test_base_conflict_rolls_back_new_classes(db_session):
    db_session.add(User(username="student1", name="原账号", role="teacher", password_hash="unused"))
    db_session.commit()
    with pytest.raises(ValueError, match="Conflicting role"):
        seed_base(db_session, "test-password")
    assert db_session.scalar(select(Class).where(Class.code == "C01")) is None
    assert db_session.scalar(select(User.role).where(User.username == "student1")) == "teacher"
