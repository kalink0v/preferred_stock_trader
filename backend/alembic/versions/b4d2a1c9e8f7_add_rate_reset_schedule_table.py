"""add_rate_reset_schedule_table

Revision ID: b4d2a1c9e8f7
Revises: a9d5f6c3b2e1
Create Date: 2026-03-02 12:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b4d2a1c9e8f7"
down_revision: Union[str, Sequence[str], None] = "a9d5f6c3b2e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "rate_reset_schedule",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("security_id", sa.Integer(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("benchmark_type", sa.String(length=20), nullable=True),
        sa.Column("spread_pct", sa.Numeric(precision=8, scale=4), nullable=False),
        sa.ForeignKeyConstraint(["security_id"], ["securities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_rate_reset_schedule_security_date",
        "rate_reset_schedule",
        ["security_id", "effective_from"],
        unique=False,
    )
    op.create_index(
        op.f("ix_rate_reset_schedule_security_id"),
        "rate_reset_schedule",
        ["security_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_rate_reset_schedule_security_id"), table_name="rate_reset_schedule")
    op.drop_index("ix_rate_reset_schedule_security_date", table_name="rate_reset_schedule")
    op.drop_table("rate_reset_schedule")
