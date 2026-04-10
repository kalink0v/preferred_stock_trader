"""add_rolling_metrics_to_calculated_metrics

Revision ID: c2d3e4f5a6b8
Revises: b1c2d3e4f5a7
Create Date: 2026-04-10

Phase 2: Add avg_bid_ask_spread_5d and change_pct_stddev_20d to calculated_metrics.
These support the behavioral stocksorters (active_buying, active_selling, abnormal_price).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c2d3e4f5a6b8"
down_revision: Union[str, Sequence[str], None] = "b1c2d3e4f5a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "calculated_metrics",
        sa.Column("avg_bid_ask_spread_5d", sa.Numeric(8, 4), nullable=True),
    )
    op.add_column(
        "calculated_metrics",
        sa.Column("change_pct_stddev_20d", sa.Numeric(8, 4), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("calculated_metrics", "change_pct_stddev_20d")
    op.drop_column("calculated_metrics", "avg_bid_ask_spread_5d")
