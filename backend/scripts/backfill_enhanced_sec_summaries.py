"""
Backfill enhanced SEC filing summaries with the new structured-facts pipeline.

Rolls every high/medium SEC filing from the last 90 days back through the
upgraded ``classify_sec_filing`` LLM prompt so that existing rows pick up:

* the rewritten category-specific summary instructions,
* the new ``listing_status`` / ``key_dates`` / ``tender_details`` columns
  populated from deterministic regex flags + LLM output, and
* refreshed ``ai_summary`` / ``trader_action`` / ``common_price_impact`` /
  ``preferred_price_impact`` prose.

The script is **update-only** — it never inserts new rows or changes the
original rule-based impact_level / impact_category. When the LLM call fails
we skip the row entirely so the existing summary stays untouched.

Usage::

    cd backend
    python scripts/backfill_enhanced_sec_summaries.py --dry-run
    python scripts/backfill_enhanced_sec_summaries.py --limit 5
    python scripts/backfill_enhanced_sec_summaries.py --symbol SCHW
    python scripts/backfill_enhanced_sec_summaries.py --days 30

Flags
-----
--dry-run          : print before/after side-by-side, write nothing
--limit N          : stop after updating N rows (default: no limit)
--symbol SYM       : only process filings for this symbol (repeatable)
--days N           : look back N days (default: 90)
--sleep-seconds S  : delay between LLM calls to respect rate limits (default: 2)
--impact LEVEL     : filter by impact (high|medium|both, default: both)

Env
---
DATABASE_URL, LLM_API_KEY : required (loaded from backend/.env if present)
LLM_PROVIDER, LLM_MODEL   : optional overrides
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
import textwrap
from datetime import datetime, timedelta, timezone
from pathlib import Path

# --- Path + .env bootstrap (mirrors scripts/reclassify_sample.py) -----------
_BACKEND = Path(__file__).resolve().parent.parent
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

_DOTENV = _BACKEND / ".env"
if _DOTENV.exists():
    with open(_DOTENV) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _key, _, _val = _line.partition("=")
                os.environ.setdefault(_key.strip(), _val.strip())

# --- Required env validation -------------------------------------------------
if not os.environ.get("DATABASE_URL"):
    print("ERROR: DATABASE_URL env var is required.", file=sys.stderr)
    sys.exit(1)
if not os.environ.get("LLM_API_KEY"):
    print("ERROR: LLM_API_KEY env var is required.", file=sys.stderr)
    sys.exit(1)

# --- Imports (after path setup) ---------------------------------------------
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from models.sec_filing_classification import SecFilingClassification
from services.llm_classifier import LLMTransientError, classify_sec_filing
from services.sec_filing_classifier import _fetch_filing_text
from services.security_market_context import get_market_context_for_single_symbol


logger = logging.getLogger("backfill_enhanced_sec_summaries")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Backfill enhanced SEC filing summaries.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print before/after only; write nothing to the database.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Stop after updating this many rows (default: no limit).",
    )
    parser.add_argument(
        "--symbol",
        action="append",
        default=None,
        metavar="SYM",
        help="Only process filings for this symbol (repeatable).",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=90,
        help="Look back this many days (default: 90).",
    )
    parser.add_argument(
        "--impact",
        choices=["high", "medium", "both"],
        default="both",
        help="Filter by impact level (default: both).",
    )
    parser.add_argument(
        "--sleep-seconds",
        type=float,
        default=2.0,
        help="Seconds to sleep between LLM calls (default: 2.0).",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable DEBUG logging.",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------

_W = 90


def _divider(char: str = "-") -> str:
    return char * _W


def _wrap(text: str | None, indent: int = 4) -> str:
    prefix = " " * indent
    return textwrap.fill(text or "(none)", width=_W, initial_indent=prefix, subsequent_indent=prefix)


def _print_before_after(
    filing: SecFilingClassification, new_result
) -> None:
    print(_divider("="))
    print(
        f"[SEC #{filing.id}] {filing.symbol} {filing.form_type or '?'} "
        f"{filing.filing_date or ''}  impact={filing.impact_level}/{filing.impact_category}"
    )
    print(f"  URL: {(filing.filing_url or '')[:80]}")
    print(_divider())
    print("  OLD ai_summary:")
    print(_wrap(filing.ai_summary))
    print("  NEW ai_summary:")
    print(_wrap(new_result.ai_summary))
    print()
    print("  OLD listing_status :", filing.listing_status or "(none)")
    print("  NEW listing_status :", new_result.listing_status or "(none)")
    if new_result.key_dates:
        print("  NEW key_dates      :")
        for kd in new_result.key_dates:
            t = f" {kd.get('time')}" if kd.get("time") else ""
            print(f"      - {kd.get('label')}: {kd.get('date')}{t}")
    if new_result.tender_details:
        print("  NEW tender_details :")
        for k, v in new_result.tender_details.items():
            print(f"      - {k}: {v}")
    print("  NEW trader_action  :", new_result.trader_action or "(none)")
    print("  NEW expected_move  :", new_result.expected_price_move)
    print()


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------


async def _select_targets(
    session_maker: async_sessionmaker,
    *,
    symbols: list[str] | None,
    days: int,
    impact: str,
) -> list[SecFilingClassification]:
    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=days)
    impact_levels = ["high", "medium"] if impact == "both" else [impact]

    async with session_maker() as session:
        stmt = (
            select(SecFilingClassification)
            .where(SecFilingClassification.impact_level.in_(impact_levels))
            .where(SecFilingClassification.classified_at >= cutoff)
            .order_by(SecFilingClassification.classified_at.desc())
        )
        if symbols:
            stmt = stmt.where(SecFilingClassification.symbol.in_([s.upper() for s in symbols]))
        rows = (await session.execute(stmt)).scalars().all()
    return list(rows)


async def _apply_update(
    session_maker: async_sessionmaker,
    filing: SecFilingClassification,
    new_result,
) -> None:
    """Write the refreshed LLM fields onto the existing row in a single UPDATE."""
    values: dict = {
        "ai_summary": new_result.ai_summary or filing.ai_summary,
        "trader_action": new_result.trader_action or filing.trader_action,
        "common_price_impact": new_result.common_price_impact or filing.common_price_impact,
        "preferred_price_impact": new_result.preferred_price_impact
        or filing.preferred_price_impact,
        "listing_status": new_result.listing_status or filing.listing_status,
        "key_dates": new_result.key_dates or filing.key_dates,
        "tender_details": new_result.tender_details or filing.tender_details,
        "classified_by": f"{filing.classified_by or 'unknown'}+backfill_enhanced",
        "classified_at": datetime.now(tz=timezone.utc),
    }
    if new_result.expected_price_move and new_result.expected_price_move != "unknown":
        values["expected_price_move"] = new_result.expected_price_move

    async with session_maker() as session:
        await session.execute(
            update(SecFilingClassification)
            .where(SecFilingClassification.id == filing.id)
            .values(**values)
        )
        await session.commit()


async def run(args: argparse.Namespace) -> int:
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    engine = create_async_engine(
        os.environ["DATABASE_URL"], echo=False, pool_size=2, max_overflow=0
    )
    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    try:
        targets = await _select_targets(
            session_maker,
            symbols=args.symbol,
            days=args.days,
            impact=args.impact,
        )
    except Exception as exc:
        logger.error("Failed to query targets: %s", exc)
        await engine.dispose()
        return 2

    print()
    print(_divider("="))
    mode = "DRY-RUN" if args.dry_run else "LIVE"
    sym_note = f" symbols={args.symbol}" if args.symbol else ""
    print(
        f"  BACKFILL ENHANCED SEC SUMMARIES [{mode}] — "
        f"days={args.days} impact={args.impact}{sym_note}"
    )
    print(f"  Candidates found: {len(targets)}"
          f" (limit={args.limit or 'none'})")
    print(_divider("="))
    print()

    processed = 0
    updated = 0
    skipped_no_content = 0
    skipped_llm_error = 0

    for filing in targets:
        if args.limit is not None and updated >= args.limit:
            break
        processed += 1

        # Prefer cached content; fall back to a live SEC fetch.
        content = filing.filing_content_cache
        if not content and filing.filing_url:
            try:
                content = await _fetch_filing_text(filing.filing_url)
            except Exception as exc:
                logger.warning(
                    "[SEC #%s] fetch_filing_text failed: %s", filing.id, exc
                )
                content = None

        if not content:
            skipped_no_content += 1
            logger.info(
                "[SEC #%s] skipping — no filing content available (cache empty, fetch failed).",
                filing.id,
            )
            continue

        # Market context mirrors what the scheduled job feeds the LLM.
        try:
            async with session_maker() as ctx_session:
                market_ctx = await get_market_context_for_single_symbol(
                    filing.symbol, session=ctx_session
                )
        except Exception as exc:
            logger.debug("[SEC #%s] market-context fetch failed: %s", filing.id, exc)
            market_ctx = None

        try:
            new_result = await classify_sec_filing(
                company=filing.symbol,
                form_type=filing.form_type or "",
                filing_date=filing.filing_date or "",
                description=filing.impact_reason or "",
                filing_content=content,
                market_context=market_ctx,
                hint_category=filing.impact_category,
            )
        except LLMTransientError as exc:
            skipped_llm_error += 1
            logger.warning("[SEC #%s] LLM error, skipping: %s", filing.id, exc)
            await asyncio.sleep(args.sleep_seconds)
            continue
        except Exception as exc:
            skipped_llm_error += 1
            logger.warning("[SEC #%s] unexpected classifier error: %s", filing.id, exc)
            await asyncio.sleep(args.sleep_seconds)
            continue

        _print_before_after(filing, new_result)

        if not args.dry_run:
            try:
                await _apply_update(session_maker, filing, new_result)
                updated += 1
            except Exception as exc:
                logger.error("[SEC #%s] DB update failed: %s", filing.id, exc)
        else:
            # Dry-run: count every row we *would* have updated so the final
            # summary is meaningful even without DB writes.
            updated += 1

        await asyncio.sleep(args.sleep_seconds)

    print(_divider("="))
    print(
        f"  DONE — processed={processed}  updated={updated}  "
        f"skipped_no_content={skipped_no_content}  skipped_llm_error={skipped_llm_error}"
    )
    if args.dry_run:
        print("  (DRY-RUN: no database writes performed.)")
    print(_divider("="))
    print()

    await engine.dispose()
    return 0


def main() -> None:
    args = _parse_args()
    exit_code = asyncio.run(run(args))
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
