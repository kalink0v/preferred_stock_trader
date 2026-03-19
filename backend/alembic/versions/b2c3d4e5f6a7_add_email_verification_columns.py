"""add_email_verification_columns

Adds email_verified, email_verified_at, unsubscribe_token to users table.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-03-19 11:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "users",
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column(
            "unsubscribe_token",
            sa.String(length=36),
            nullable=False,
            server_default=sa.text("gen_random_uuid()::text"),
        ),
    )
    op.create_unique_constraint("uq_users_unsubscribe_token", "users", ["unsubscribe_token"])


def downgrade() -> None:
    op.drop_constraint("uq_users_unsubscribe_token", "users", type_="unique")
    op.drop_column("users", "unsubscribe_token")
    op.drop_column("users", "email_verified_at")
    op.drop_column("users", "email_verified")
