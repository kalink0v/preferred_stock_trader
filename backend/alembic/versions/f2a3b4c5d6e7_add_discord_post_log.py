"""add_discord_post_log

Revision ID: f2a3b4c5d6e7
Revises: e1f2a3b4c5d6
Create Date: 2026-04-16 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "f2a3b4c5d6e7"
down_revision: Union[str, Sequence[str], None] = "e1f2a3b4c5d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "discord_post_log",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_type", sa.String(length=10), nullable=False),
        sa.Column("event_id", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_type", "event_id", name="uq_discord_post_log_event"),
    )
    op.create_index(
        "ix_discord_post_log_event_type", "discord_post_log", ["event_type"], unique=False
    )
    op.create_index(
        "ix_discord_post_log_status", "discord_post_log", ["status"], unique=False
    )
    op.create_index(
        "ix_discord_post_log_created_at", "discord_post_log", ["created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_discord_post_log_created_at", table_name="discord_post_log")
    op.drop_index("ix_discord_post_log_status", table_name="discord_post_log")
    op.drop_index("ix_discord_post_log_event_type", table_name="discord_post_log")
    op.drop_table("discord_post_log")
