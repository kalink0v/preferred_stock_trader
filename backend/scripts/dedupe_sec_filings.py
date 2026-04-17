"""
One-shot SEC filing classification dedupe.

Before we added the ``accession_number`` column, the same SEC filing could
land in ``sec_filing_classifications`` twice: once via the daily FMP
``classify_sec_filings`` job (using FMP's per-document ``finalLink`` URL and
the parent-common symbol) and once via the every-2-min ``poll_edgar_rss``
job (using EDGAR's Atom index URL and the preferred symbol). The Alembic
migration backfilled ``accession_number`` for the lowest-id row in each
duplicate group but deliberately left the losers with NULL accession so we
could reconcile them here.

This script:

1. Re-runs the URL→accession backfill for any rows still missing one.
2. Groups rows by ``accession_number`` and, for each group with >1 row,
   picks a winner by (a) has ``ai_summary``, (b) ``classified_by`` mentions
   ``llm``, (c) symbol is a known common-stock ticker, (d) earliest
   ``classified_at``.
3. Copies any non-null columns the winner is missing (``ai_summary``,
   ``trader_action``, ``common_price_impact``, ``preferred_price_impact``,
   ``filing_content_cache``) from the losers.
4. Deletes the losers.
5. Prints a summary.

Run from ``backend/``::

    python scripts/dedupe_sec_filings.py --dry-run    # report only
    python scripts/dedupe_sec_filings.py              # apply changes

Safe to re-run; becomes a no-op once the table is clean.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _load_env() -> None:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("dedupe_sec_filings")


_MERGEABLE_FIELDS = (
    "ai_summary",
    "trader_action",
    "common_price_impact",
    "preferred_price_impact",
    "filing_content_cache",
    "expected_price_move",
)


def _winner_key(row, common_symbols: set[str]) -> tuple:
    """
    Sort key — lower is better, so the first row after sort becomes the winner.

    Priority: richer payload > LLM-classified > common-ticker symbol > earliest.
    """
    has_summary = 0 if row.ai_summary else 1
    classified_by = (row.classified_by or "").lower()
    has_llm = 0 if "llm" in classified_by else 1
    sym = (row.symbol or "").strip().upper()
    is_common = 0 if sym in common_symbols else 1
    classified_at = row.classified_at
    return (has_summary, has_llm, is_common, classified_at)


async def _run(args: argparse.Namespace) -> int:
    from database import async_session_maker
    from models.sec_filing_classification import SecFilingClassification
    from models.security import Security
    from services.edgar_accession import extract_accession_number
    from sqlalchemy import delete, select, update

    async with async_session_maker() as session:
        # Load common-stock tickers so we can prefer them as the winner's symbol.
        common_rows = await session.execute(
            select(Security.common_stock_symbol)
            .where(Security.common_stock_symbol.isnot(None))
        )
        common_symbols: set[str] = {
            (row[0] or "").strip().upper()
            for row in common_rows.all()
            if (row[0] or "").strip()
        }

        # Group every row by its derived accession number (re-computed from
        # filing_url so we catch rows the migration left NULL on purpose).
        all_rows = await session.execute(
            select(SecFilingClassification)
            .order_by(SecFilingClassification.classified_at.asc())
        )
        rows = list(all_rows.scalars().all())

        groups: dict[str, list] = defaultdict(list)
        unparseable = 0
        for row in rows:
            acc = row.accession_number or extract_accession_number(row.filing_url)
            if not acc:
                unparseable += 1
                continue
            groups[acc].append(row)

        total_groups = len(groups)
        duplicate_groups = [(acc, g) for acc, g in groups.items() if len(g) > 1]
        singleton_backfill_needed = [
            (acc, g[0]) for acc, g in groups.items()
            if len(g) == 1 and not g[0].accession_number
        ]

        backfilled = 0
        merged_fields = 0
        deleted = 0

        # 1. Backfill singletons (no duplicates → safe to set accession_number).
        for acc, row in singleton_backfill_needed:
            if args.dry_run:
                backfilled += 1
                continue
            await session.execute(
                update(SecFilingClassification)
                .where(SecFilingClassification.id == row.id)
                .values(accession_number=acc)
            )
            backfilled += 1

        # 2. Dedupe groups with >1 row.
        for acc, group in duplicate_groups:
            group.sort(key=lambda r: _winner_key(r, common_symbols))
            winner, *losers = group

            # Promote winner: ensure it owns the accession, prefer common-stock
            # ticker if any row in the group has one.
            best_common = next(
                (
                    (r.symbol or "").strip().upper()
                    for r in [winner, *losers]
                    if (r.symbol or "").strip().upper() in common_symbols
                ),
                (winner.symbol or "").strip().upper(),
            )

            winner_updates: dict[str, object] = {}
            if winner.accession_number != acc:
                winner_updates["accession_number"] = acc
            if best_common and best_common != (winner.symbol or "").strip().upper():
                winner_updates["symbol"] = best_common

            # Pull richer fields from losers if the winner is missing them.
            for field in _MERGEABLE_FIELDS:
                if getattr(winner, field):
                    continue
                for loser in losers:
                    val = getattr(loser, field)
                    if val:
                        winner_updates[field] = val
                        merged_fields += 1
                        break

            if args.dry_run:
                deleted += len(losers)
                continue

            loser_ids = [l.id for l in losers]

            # Null out loser accession_numbers FIRST so the winner's update
            # below (and the partial unique index) don't conflict.
            await session.execute(
                update(SecFilingClassification)
                .where(SecFilingClassification.id.in_(loser_ids))
                .values(accession_number=None)
            )

            if winner_updates:
                await session.execute(
                    update(SecFilingClassification)
                    .where(SecFilingClassification.id == winner.id)
                    .values(**winner_updates)
                )

            await session.execute(
                delete(SecFilingClassification)
                .where(SecFilingClassification.id.in_(loser_ids))
            )
            deleted += len(losers)

        if not args.dry_run:
            await session.commit()

    print()
    print("=" * 60)
    print("SEC FILING DEDUPE")
    print("=" * 60)
    print(f"  Mode:                {'DRY RUN' if args.dry_run else 'APPLY'}")
    print(f"  Total rows scanned:  {len(rows)}")
    print(f"  Unparseable URLs:    {unparseable}")
    print(f"  Accession groups:    {total_groups}")
    print(f"  Duplicate groups:    {len(duplicate_groups)}")
    print(f"  Rows backfilled:     {backfilled}")
    print(f"  Fields merged:       {merged_fields}")
    print(f"  Rows deleted:        {deleted}")
    print()
    return 0


def main() -> int:
    _load_env()
    parser = argparse.ArgumentParser(
        description="Dedupe sec_filing_classifications by accession_number.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report the changes that would be made without modifying the DB.",
    )
    args = parser.parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
