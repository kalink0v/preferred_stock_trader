"""add_listing_status_key_dates_tender_details_to_sec_filings

Adds three structured-fact columns to ``sec_filing_classifications`` so that
trader-critical data points extracted from SEC filings can be stored and
rendered on the UI as first-class fields, instead of being buried inside
the free-text ``ai_summary``.

Columns:

* ``listing_status`` (VARCHAR(100)) — short machine-parseable token, e.g.
  ``listed:NYSE:SCHW-J``, ``unlisted``, ``delisting_intent``, ``unknown``.
* ``key_dates`` (JSONB) — array of ``{label, date, time?}`` objects captured
  from the filing (expiration, early tender, withdrawal, redemption, ...).
* ``tender_details`` (JSONB) — object with structured tender-offer terms
  (tender price, early-tender premium, pro-ration, min condition, post-tender
  listing).

All three columns are nullable — existing rows are unaffected until they
are re-classified by the enhanced pipeline.

Revision ID: b5c8d1e2f3a4
Revises: acc7b4c1d2e3
Create Date: 2026-04-21 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "b5c8d1e2f3a4"
down_revision: Union[str, Sequence[str], None] = "acc7b4c1d2e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "sec_filing_classifications",
        sa.Column("listing_status", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "sec_filing_classifications",
        sa.Column("key_dates", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "sec_filing_classifications",
        sa.Column(
            "tender_details", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
    )


def downgrade() -> None:
    op.drop_column("sec_filing_classifications", "tender_details")
    op.drop_column("sec_filing_classifications", "key_dates")
    op.drop_column("sec_filing_classifications", "listing_status")
