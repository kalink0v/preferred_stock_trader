"""add is_active and notes to securities

Revision ID: f3a1b2c4d5e6
Revises: 44aca01b335c
Create Date: 2026-03-10

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "f3a1b2c4d5e6"
down_revision = "44aca01b335c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "securities",
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "securities",
        sa.Column("notes", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("securities", "notes")
    op.drop_column("securities", "is_active")
