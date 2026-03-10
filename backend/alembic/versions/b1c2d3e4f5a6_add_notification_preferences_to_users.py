"""add_notification_preferences_to_users

Revision ID: b1c2d3e4f5a6
Revises: a749452d7a56
Create Date: 2026-03-10 00:00:00.000000

M40: adds notification preference columns to the users table for
market-moving news alerts, SEC filing alerts, and price threshold alerts.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b1c2d3e4f5a6"
down_revision: Union[str, Sequence[str], None] = "f3a1b2c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add notification preference columns to users."""
    # News alert columns
    op.add_column(
        "users",
        sa.Column(
            "notify_news_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "notify_news_impact_high",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "notify_news_impact_medium",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "notify_news_categories",
            postgresql.ARRAY(sa.String()),
            nullable=True,
        ),
    )
    # SEC filing alert columns
    op.add_column(
        "users",
        sa.Column(
            "notify_sec_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "notify_sec_impact_high",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "notify_sec_impact_medium",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "notify_sec_categories",
            postgresql.ARRAY(sa.String()),
            nullable=True,
        ),
    )
    # Price alert toggle
    op.add_column(
        "users",
        sa.Column(
            "notify_price_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    """Remove notification preference columns from users."""
    op.drop_column("users", "notify_price_enabled")
    op.drop_column("users", "notify_sec_categories")
    op.drop_column("users", "notify_sec_impact_medium")
    op.drop_column("users", "notify_sec_impact_high")
    op.drop_column("users", "notify_sec_enabled")
    op.drop_column("users", "notify_news_categories")
    op.drop_column("users", "notify_news_impact_medium")
    op.drop_column("users", "notify_news_impact_high")
    op.drop_column("users", "notify_news_enabled")
