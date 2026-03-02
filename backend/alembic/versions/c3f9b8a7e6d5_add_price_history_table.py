"""add_price_history_table

Revision ID: c3f9b8a7e6d5
Revises: b4d2a1c9e8f7
Create Date: 2026-03-02 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c3f9b8a7e6d5"
down_revision: Union[str, Sequence[str], None] = "b4d2a1c9e8f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "price_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("security_id", sa.Integer(), nullable=False),
        sa.Column("price_date", sa.Date(), nullable=False),
        sa.Column("open", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column("high", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column("low", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column("close", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column("volume", sa.BIGINT(), nullable=True),
        sa.Column("vwap", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column("source", sa.String(length=20), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["security_id"], ["securities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("security_id", "price_date", name="uq_price_history_security_date"),
    )
    op.create_index(op.f("ix_price_history_security_id"), "price_history", ["security_id"], unique=False)
    op.create_index(op.f("ix_price_history_price_date"), "price_history", ["price_date"], unique=False)
    op.create_index(
        "ix_price_history_security_date",
        "price_history",
        ["security_id", "price_date"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_price_history_security_date", table_name="price_history")
    op.drop_index(op.f("ix_price_history_price_date"), table_name="price_history")
    op.drop_index(op.f("ix_price_history_security_id"), table_name="price_history")
    op.drop_table("price_history")
