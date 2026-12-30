"""Manage accounts and retire the original seed labels."""

import sqlalchemy as sa
from alembic import op

revision = "a26b71fc3204"
down_revision = "5dd02f7906ec"


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true")
    )
    op.add_column(
        "users",
        sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(
        "users", sa.Column("session_version", sa.Integer(), nullable=False, server_default="0")
    )
    # Only the original seed roster used shared student credentials.
    op.execute("""
        UPDATE users u SET must_change_password = true FROM classes c
        WHERE c.id = u.class_id AND u.role = 'student' AND c.code IN ('C01', 'C02')
        AND (u.username = 'student' || right(c.code, 1)
             OR u.username ~ ('^' || lower(c.code) || '_(0[2-9]|10)$'))
    """)
    # Match exact published titles and owners. Preserve manually renamed courses.
    op.execute("""
        WITH labels(owner, course, old_title, title) AS (VALUES
            ('teacher1','Python 程序设计','【演示 H1】基础练习','作业 1 · 基础练习'),
            ('teacher1','Python 程序设计','【演示 T1】阶段测验','测试 1 · 阶段测验'),
            ('teacher1','Python 程序设计','【演示 H2】记录整理','作业 2 · 记录整理'),
            ('teacher1','Python 程序设计','【演示 H3】序列与文本','作业 3 · 序列与文本'),
            ('teacher1','Python 程序设计','【演示 T2】一班随堂测验','测试 2 · 一班随堂测验'),
            ('teacher2','数据处理基础','【演示 D1】数据清洗','作业 1 · 数据清洗')
        ), renamed AS (
            UPDATE assignments a SET title = l.title
            FROM courses c JOIN users u ON u.id = c.teacher_id
            JOIN labels l ON l.owner = u.username
            WHERE a.course_id = c.id AND a.published_at IS NOT NULL AND a.title = l.old_title
            RETURNING a.course_id, l.course
        )
        UPDATE courses c SET name = r.course FROM renamed r
        WHERE c.id = r.course_id AND c.name = r.course || '（演示）'
    """)


def downgrade() -> None:
    # Do not re-label user content that may have been authored since the upgrade.
    op.drop_column("users", "session_version")
    op.drop_column("users", "must_change_password")
    op.drop_column("users", "is_active")
