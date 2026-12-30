"""Create base accounts or a complete, repeatable course demo."""

import argparse

from sqlalchemy.orm import Session

from app.core.config import DEMO_DATABASE, SeedSettings, Settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import User
from app.repositories import users
from scripts import demo, demo_data

CLASSES = {"C01": "一班", "C02": "二班"}
ACCOUNTS = (
    ("student1", "学生甲", "student", "C01"),
    ("student2", "学生乙", "student", "C02"),
    ("teacher1", "张老师", "teacher", None),
    ("teacher2", "李老师", "teacher", None),
    ("admin", "管理员", "admin", None),
)


def _seed_accounts(
    db: Session, credentials: SeedSettings, *, include_demo: bool = False
) -> tuple[int, int, dict[str, User]]:
    class_ids = {}
    people = {}
    added_classes = added_users = 0
    for code, name in CLASSES.items():
        group = users.find_class(db, code)
        if group is None:
            group = users.insert_class(db, code, name)
            added_classes += 1
        class_ids[code] = group.id

    accounts = ACCOUNTS + demo_data.EXTRA_ACCOUNTS if include_demo else ACCOUNTS
    for username, name, role, code in accounts:
        class_id = class_ids[code] if code else None
        person = users.find_user(db, username)
        if person is None:
            password = (
                credentials.seed_password.get_secret_value()
                if role == "student"
                else credentials.staff_password(username)
            )
            person = users.insert_user(
                db,
                username=username,
                name=name,
                password_hash=hash_password(password),
                role=role,
                class_id=class_id,
            )
            if person is None:
                raise ValueError(f"Concurrent registration of {username}. No changes saved.")
            person.must_change_password = True
            added_users += 1
        elif (person.role, person.class_id) != (role, class_id):
            raise ValueError(f"Conflicting role or class for {username}. No changes saved.")
        people[username] = person
    return added_classes, added_users, people


def seed_base(db: Session, credentials: SeedSettings) -> tuple[int, int]:
    with db.begin():
        classes, accounts, _ = _seed_accounts(db, credentials)
        return classes, accounts


def seed_demo(db: Session, credentials: SeedSettings) -> dict[str, int]:
    with db.begin():
        classes, accounts, people = _seed_accounts(db, credentials, include_demo=True)
        return {"classes": classes, "users": accounts, **demo.seed_courses(db, people)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--base", action="store_true", help="create base accounts")
    mode.add_argument(
        "--demo", action="store_true", help="seed courses and papers in exam_demo"
    )
    args = parser.parse_args()
    settings = Settings()
    if settings.app_env != "development":
        raise SystemExit("Seed data is only for development. APP_ENV must be development.")
    if args.demo and settings.sqlalchemy_url.database != DEMO_DATABASE:
        raise SystemExit(f"--demo requires DATABASE_URL to point to {DEMO_DATABASE}.")
    try:
        with SessionLocal() as db:
            credentials = SeedSettings()
            if args.demo:
                added = seed_demo(db, credentials)
            else:
                classes, accounts = seed_base(db, credentials)
                added = {"classes": classes, "users": accounts}
    except ValueError as error:
        raise SystemExit(str(error)) from None
    summary = ", ".join(f"{count} {name}" for name, count in added.items())
    print(f"{settings.sqlalchemy_url.database}: added {summary}")


if __name__ == "__main__":
    main()
