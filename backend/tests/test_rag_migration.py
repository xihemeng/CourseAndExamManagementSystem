"""Only exercise the new downgrade inside an empty, transaction-local schema."""

from uuid import uuid4

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text


def test_rag_isolated_reversal(db_session):
    conn = db_session.connection()
    assert conn.scalar(text("SELECT current_database()")) == "exam_test"
    schema = "rag_" + uuid4().hex
    conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    conn.exec_driver_sql(f'SET LOCAL search_path TO "{schema}", public')
    assert conn.scalar(text("SELECT current_schema()")) == schema
    scripts = ScriptDirectory.from_config(Config("alembic.ini"))
    with Operations.context(MigrationContext.configure(conn)):
        for revision in reversed(list(scripts.walk_revisions(head="cf2b67220a8f"))):
            revision.module.upgrade()

        def present():
            return conn.scalar(
                text("SELECT to_regclass(:name)"), {"name": schema + ".qa_turn_sources"}
            )

        assert present()
        rag = scripts.get_revision("cf2b67220a8f").module
        rag.downgrade()
        assert not present()
        rag.upgrade()
        assert present()
