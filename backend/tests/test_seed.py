import pytest
from sqlalchemy import func, select

from app.core.security import verify_password
from app.models import Class, Course, Submission, User
from scripts.seed import main, seed_base


def test_seed_cli_refuses_test_database(monkeypatch):
    monkeypatch.setattr("sys.argv", ["scripts.seed", "--base"])
    with pytest.raises(SystemExit, match="only for development"):
        main()


def test_base_is_repeatable_and_does_not_reset_passwords(db_session, credentials):
    assert seed_base(db_session, credentials("test-password")) == (2, 5)
    assert seed_base(db_session, credentials("another-password")) == (0, 0)
    accounts = db_session.scalars(select(User).order_by(User.username)).all()
    assert [row.role for row in accounts] == [
        "admin",
        "student",
        "student",
        "teacher",
        "teacher",
    ]
    assert [db_session.get(Class, row.class_id).code for row in accounts if row.class_id] == [
        "C01",
        "C02",
    ]
    assert len({row.password_hash for row in accounts}) == 5
    assert all(row.must_change_password for row in accounts)
    for row in accounts:
        expected = "test-password" if row.role == "student" else f"initial-{row.username}-test"
        assert verify_password(expected, row.password_hash)
        if row.role != "student":
            assert not verify_password("test-password", row.password_hash)
    assert db_session.scalar(select(func.count()).select_from(Course)) == 0
    assert db_session.scalar(select(func.count()).select_from(Submission)) == 0


def test_base_conflict_rolls_back_new_classes(db_session, credentials):
    db_session.add(
        User(username="student1", name="原账号", role="teacher", password_hash="unused")
    )
    db_session.commit()
    with pytest.raises(ValueError, match="Conflicting role"):
        seed_base(db_session, credentials("test-password"))
    assert db_session.scalar(select(Class).where(Class.code == "C01")) is None
    assert db_session.scalar(select(User.role).where(User.username == "student1")) == "teacher"


def test_separate_credentials_and_upgrade_environment(tmp_path, monkeypatch, credentials):
    from scripts import init_dev

    with pytest.raises(ValueError):
        credentials("initial-admin-test")
    monkeypatch.setattr(init_dev, "ROOT", tmp_path)
    path = tmp_path / ".env"
    original = "SEED_PASSWORD=student-old\nSEED_TEACHER1_PASSWORD=existing-teacher1"
    path.write_text(original)
    init_dev.prepare_env()
    updated = path.read_text()
    assert updated.startswith(original)
    assert len(set(line.split("=")[1] for line in updated.splitlines() if line)) == 4
    init_dev.prepare_env()
    assert path.read_text() == updated


def test_upgrade_rotates_only_shared_staff_passwords(db_session, monkeypatch):
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from app.core.config import ROOT
    from app.core.security import hash_password

    shared = "old-student-password"
    monkeypatch.setenv("SEED_PASSWORD", shared)
    for name in ("admin", "teacher1", "teacher2"):
        monkeypatch.setenv(f"SEED_{name.upper()}_PASSWORD", f"separate-{name}-initial")
        db_session.add(
            User(
                username=name,
                name=name,
                role="admin" if name == "admin" else "teacher",
                password_hash=hash_password("chosen-before" if name == "teacher2" else shared),
            )
        )
    db_session.flush()
    scripts = ScriptDirectory.from_config(Config(str(ROOT / "backend" / "alembic.ini")))
    migration = scripts.get_revision("b2d687c14f61").module
    monkeypatch.setattr(migration.op, "get_bind", db_session.connection)
    migration._rotate_shared_passwords()
    db_session.expire_all()
    for user in db_session.scalars(select(User)):
        if user.username == "teacher2":
            assert not user.must_change_password and user.session_version == 0
            assert verify_password("chosen-before", user.password_hash)
        else:
            assert user.must_change_password and user.session_version == 1
            assert verify_password(f"separate-{user.username}-initial", user.password_hash)
            assert not verify_password(shared, user.password_hash)
