"""Separate staff credentials, retain filenames and track course withdrawals."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import TSTZMULTIRANGE

revision = "b2d687c14f61"
down_revision = "a26b71fc3204"


def _rotate_shared_passwords() -> None:
    db = op.get_bind()
    staff = db.execute(
        sa.text("""
        SELECT id, username, password_hash FROM users
        WHERE (username='admin' AND role='admin')
           OR (username IN ('teacher1','teacher2') AND role='teacher')
        FOR UPDATE
    """)
    ).all()
    if not staff:
        return

    from passlib.hash import bcrypt
    from app.core.config import SeedSettings

    try:
        settings = SeedSettings()
    except ValueError:
        raise RuntimeError(
            "Run scripts.init_dev.prepare_env() and check SEED_* passwords before upgrading."
        ) from None
    for row in staff:
        if bcrypt.verify(settings.seed_password.get_secret_value(), row.password_hash):
            db.execute(
                sa.text("""UPDATE users SET password_hash=:hashed, must_change_password=true,
                           session_version=session_version+1 WHERE id=:id"""),
                {"id": row.id, "hashed": bcrypt.hash(settings.staff_password(row.username))},
            )


def upgrade() -> None:
    op.add_column("submissions", sa.Column("file_name", sa.Text()))
    op.add_column("enrollments", sa.Column("withdrawn_at", sa.DateTime(timezone=True)))
    op.add_column(
        "enrollments",
        sa.Column("absences", TSTZMULTIRANGE(), nullable=False, server_default="{}"),
    )
    _rotate_shared_passwords()


def downgrade() -> None:
    # Never restore the shared password or silently reinstate withdrawn students.
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS(SELECT FROM enrollments WHERE withdrawn_at IS NOT NULL OR absences <> '{}'::tstzmultirange)"
        )
    ):
        raise RuntimeError("Downgrade would discard withdrawal history.")
    op.drop_column("enrollments", "absences")
    op.drop_column("enrollments", "withdrawn_at")
    op.drop_column("submissions", "file_name")
