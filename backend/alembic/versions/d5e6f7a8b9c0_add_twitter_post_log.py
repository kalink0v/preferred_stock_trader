"""add_twitter_post_log

Revision ID: d5e6f7a8b9c0
Revises: c2d3e4f5a6b8
Create Date: 2026-04-15 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "d5e6f7a8b9c0"
down_revision: Union[str, Sequence[str], None] = "c2d3e4f5a6b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "twitter_post_log",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_type", sa.String(length=10), nullable=False),
        sa.Column("event_id", sa.String(length=50), nullable=False),
        sa.Column("tweet_id", sa.String(length=30), nullable=True),
        sa.Column("tweet_text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_type", "event_id", name="uq_twitter_post_log_event"),
    )
    op.create_index("ix_twitter_post_log_event_type", "twitter_post_log", ["event_type"], unique=False)
    op.create_index("ix_twitter_post_log_status", "twitter_post_log", ["status"], unique=False)
    op.create_index("ix_twitter_post_log_created_at", "twitter_post_log", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_twitter_post_log_created_at", table_name="twitter_post_log")
    op.drop_index("ix_twitter_post_log_status", table_name="twitter_post_log")
    op.drop_index("ix_twitter_post_log_event_type", table_name="twitter_post_log")
    op.drop_table("twitter_post_log")
