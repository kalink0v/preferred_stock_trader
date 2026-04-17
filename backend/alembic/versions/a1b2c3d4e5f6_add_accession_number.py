"""add_accession_number_to_sec_filings

Canonical accession-number dedupe key for sec_filing_classifications.

Same SEC filing is ingested from both FMP (finalLink URL) and EDGAR Atom
(index URL). The existing ``filing_url`` unique index never fires because
the two paths produce different URL strings for the same filing, so we
end up with duplicate rows and duplicate LLM calls. Adding a nullable
``accession_number`` column with a partial unique index lets us collapse
both paths to one row via ``ON CONFLICT``.

The migration backfills ``accession_number`` from existing ``filing_url``
values best-effort. Rows where the accession can't be parsed stay NULL
(the partial index tolerates NULLs), and actual duplicate groups are
handled by the one-shot ``scripts/dedupe_sec_filings.py`` CLI — not here,
to keep migrations safe.

Revision ID: a1b2c3d4e5f6
Revises: f2a3b4c5d6e7
Create Date: 2026-04-17 20:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "f2a3b4c5d6e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "sec_filing_classifications",
        sa.Column("accession_number", sa.String(length=25), nullable=True),
    )

    # Backfill from existing filing_url values. Two patterns, both handled in
    # SQL so we don't need to load every row into Python.
    #
    # 1) Dashed form already present anywhere in the URL
    #    (e.g. EDGAR Atom `.../0001040971-26-000056-index.htm`).
    op.execute(
        """
        UPDATE sec_filing_classifications
        SET accession_number = substring(
            filing_url FROM '([0-9]{10}-[0-9]{2}-[0-9]{6})'
        )
        WHERE accession_number IS NULL
          AND filing_url ~ '[0-9]{10}-[0-9]{2}-[0-9]{6}'
        """
    )

    # 2) Un-dashed 18-digit folder under /Archives/edgar/data/{CIK}/{folder}/...
    #    (e.g. FMP finalLink `.../1040971/000104097126000056/slg-...-10q.htm`).
    op.execute(
        """
        UPDATE sec_filing_classifications
        SET accession_number =
            substring(m FROM 1 FOR 10) || '-' ||
            substring(m FROM 11 FOR 2) || '-' ||
            substring(m FROM 13 FOR 6)
        FROM (
            SELECT id,
                   substring(filing_url FROM '/Archives/edgar/data/[0-9]+/([0-9]{18})/') AS m
            FROM sec_filing_classifications
            WHERE accession_number IS NULL
        ) AS parsed
        WHERE sec_filing_classifications.id = parsed.id
          AND parsed.m IS NOT NULL
        """
    )

    # The partial unique index must not fail on existing duplicate groups.
    # Keep the lowest-id row in each duplicate accession group populated and
    # null-out the rest. The one-shot ``scripts/dedupe_sec_filings.py`` CLI
    # re-runs the backfill and merges/deletes the losers.
    op.execute(
        """
        UPDATE sec_filing_classifications
        SET accession_number = NULL
        WHERE id IN (
            SELECT id
            FROM (
                SELECT id,
                       ROW_NUMBER() OVER (
                           PARTITION BY accession_number
                           ORDER BY id ASC
                       ) AS rn
                FROM sec_filing_classifications
                WHERE accession_number IS NOT NULL
            ) ranked
            WHERE rn > 1
        )
        """
    )

    # Partial unique index — tolerates legacy rows with NULL accession.
    op.create_index(
        "ix_sec_filing_cls_accession",
        "sec_filing_classifications",
        ["accession_number"],
        unique=True,
        postgresql_where=sa.text("accession_number IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_sec_filing_cls_accession",
        table_name="sec_filing_classifications",
    )
    op.drop_column("sec_filing_classifications", "accession_number")
