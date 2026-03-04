"""etf_holdings_unmatched_rows

Allow storing unmatched ETF holdings (no security in our DB) by making
security_id nullable and adding raw_ticker / raw_name / raw_cusip columns.
A partial unique index handles both matched and unmatched rows cleanly.

Revision ID: d1e2f3a4b5c6
Revises: c3f9b8a7e6d5
Create Date: 2026-03-03
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d1e2f3a4b5c6"
down_revision: Union[str, Sequence[str], None] = "c3f9b8a7e6d5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Drop the old NOT NULL unique constraint (includes security_id NOT NULL)
    op.drop_constraint("uq_etf_holdings_etf_security_date", "etf_holdings", type_="unique")

    # 2. Make security_id nullable
    op.alter_column("etf_holdings", "security_id", nullable=True)

    # 3. Add raw columns for unmatched rows
    op.add_column("etf_holdings", sa.Column("raw_ticker", sa.String(20), nullable=True))
    op.add_column("etf_holdings", sa.Column("raw_name", sa.String(200), nullable=True))
    op.add_column("etf_holdings", sa.Column("raw_cusip", sa.String(20), nullable=True))

    # 4. Partial unique index for MATCHED rows (security_id IS NOT NULL)
    op.create_index(
        "uq_etf_holdings_matched",
        "etf_holdings",
        ["etf_symbol", "security_id", "snapshot_date"],
        unique=True,
        postgresql_where=sa.text("security_id IS NOT NULL"),
    )

    # 5. Partial unique index for UNMATCHED rows (security_id IS NULL), keyed by raw_ticker
    op.create_index(
        "uq_etf_holdings_unmatched",
        "etf_holdings",
        ["etf_symbol", "raw_ticker", "snapshot_date"],
        unique=True,
        postgresql_where=sa.text("security_id IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_etf_holdings_unmatched", table_name="etf_holdings")
    op.drop_index("uq_etf_holdings_matched", table_name="etf_holdings")
    op.drop_column("etf_holdings", "raw_cusip")
    op.drop_column("etf_holdings", "raw_name")
    op.drop_column("etf_holdings", "raw_ticker")
    op.alter_column("etf_holdings", "security_id", nullable=False)
    op.create_unique_constraint(
        "uq_etf_holdings_etf_security_date",
        "etf_holdings",
        ["etf_symbol", "security_id", "snapshot_date"],
    )
