"""add_bid_ask_to_price_history

Revision ID: b1c2d3e4f5a7
Revises: 3e11cad5d4bc
Create Date: 2026-04-10

Phase 2: Add bid/ask daily snapshot columns to price_history.
These are populated by fetch_prices going forward; historical rows stay NULL.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b1c2d3e4f5a7"
down_revision: Union[str, Sequence[str], None] = "3e11cad5d4bc"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "price_history",
        sa.Column("bid", sa.Numeric(10, 4), nullable=True),
    )
    op.add_column(
        "price_history",
        sa.Column("ask", sa.Numeric(10, 4), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("price_history", "ask")
    op.drop_column("price_history", "bid")
