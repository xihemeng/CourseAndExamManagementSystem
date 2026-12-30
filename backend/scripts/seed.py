"""Create development classes and accounts without changing existing passwords."""

import argparse

from sqlalchemy.orm import Session

from app.core.config import SeedSettings, Settings
from app.core.security import hash_password, validate_password
from app.db.session import SessionLocal
from app.repositories import users

CLASSES = {"C01": "一班", "C02": "二班"}
ACCOUNTS = (
    ("student1", "学生甲", "student", "C01"),
    ("student2", "学生乙", "student", "C02"),
    ("teacher1", "张老师", "teacher", None),
    ("teacher2", "李老师", "teacher", None),
    ("admin", "管理员", "admin", None),
)


def seed_base(db: Session, password: str) -> tuple[int, int]:
    validate_password(password)
    if password == "REPLACE_SEED_PASSWORD":
        raise ValueError("Set SEED_PASSWORD before creating development accounts.")

    class_ids = {}
    added_classes = added_users = 0
    with db.begin():
        for code, name in CLASSES.items():
            group = users.find_class(db, code)
            if group is None:
                group = users.insert_class(db, code, name)
                added_classes += 1
            class_ids[code] = group.id

        for username, name, role, code in ACCOUNTS:
            class_id = class_ids[code] if code else None
            existing = users.find_user(db, username)
            if existing is not None:
                if (existing.role, existing.class_id) != (role, class_id):
                    raise ValueError(f"Conflicting role or class for {username}. No changes saved.")
                continue
            created = users.insert_user(
                db,
                username=username,
                name=name,
                password_hash=hash_password(password),
                role=role,
                class_id=class_id,
            )
            if created is None:
                raise ValueError(f"Concurrent registration of {username}. No changes saved.")
            added_users += 1
    return added_classes, added_users


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", action="store_true", required=True, help="create base accounts")
    parser.parse_args()
    settings = Settings()
    if settings.app_env != "development":
        raise SystemExit("Seed data is only for development. APP_ENV must be development.")
    try:
        with SessionLocal() as db:
            counts = seed_base(db, SeedSettings().seed_password.get_secret_value())
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print(f"{settings.sqlalchemy_url.database}: added {counts[0]} classes, {counts[1]} users")


if __name__ == "__main__":
    main()
