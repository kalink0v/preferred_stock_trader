"""
One-time historical data backfill script.

Fetches up to 1 year of historical news and SEC filings from FMP and stores
them in the database.  No existing files are modified — this script is fully
standalone.

Run from the backend directory:
    python scripts/backfill_historical_data.py              # news + SEC, 90 days
    python scripts/backfill_historical_data.py --news-only  # news only
    python scripts/backfill_historical_data.py --sec-only   # SEC filings only
    python scripts/backfill_historical_data.py --days 90    # shorter lookback
    python scripts/backfill_historical_data.py --symbol BAC # single symbol test
    python scripts/backfill_historical_data.py --dry-run    # no DB writes

The running scheduler is unaffected — both news and SEC pipelines use
ON CONFLICT / dedup logic so re-runs are always safe.

Recommended follow-up:
    python scripts/backfill_classify.py   # LLM-classify the newly inserted news
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# ---------------------------------------------------------------------------
# Env loading (same pattern as other backfill scripts)
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("backfill")


# ---------------------------------------------------------------------------
# Imports that need env loaded first
# ---------------------------------------------------------------------------

def _late_imports():
    from database import async_session_maker
    from models.news_article import NewsArticle
    from models.security import Security
    from services.fmp_service import FMPService, FMPServiceError
    from services.keyword_prefilter import LLM_THRESHOLD, prefilter_article
    from services.news_classifier import classify_publisher
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from jobs.classify_sec_filings import classify_recent_sec_filings
    return (
        async_session_maker, NewsArticle, Security,
        FMPService, FMPServiceError, LLM_THRESHOLD, prefilter_article,
        classify_publisher, select, pg_insert, classify_recent_sec_filings,
    )


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class BackfillResult:
    # News
    news_symbols_queried: int = 0
    news_pages_fetched: int = 0
    news_articles_total: int = 0
    news_articles_inserted: int = 0
    news_articles_updated: int = 0
    news_articles_skipped: int = 0
    news_errors: list[str] = field(default_factory=list)
    # SEC
    sec_symbols_processed: int = 0
    sec_filings_classified: int = 0
    sec_filings_skipped: int = 0
    sec_errors: int = 0


# ---------------------------------------------------------------------------
# News backfill
# ---------------------------------------------------------------------------

_NEWS_LIMIT_PER_PAGE = 500   # max articles per FMP page request
_NEWS_SYMBOL_BATCH_SIZE = 10  # symbols per FMP request (smaller batches → more results per symbol)
_NEWS_MAX_PAGES = 20          # safety cap per symbol batch

async def _backfill_news(
    *,
    from_date: date,
    to_date: date,
    single_symbol: str | None,
    dry_run: bool,
) -> BackfillResult:
    (
        async_session_maker, NewsArticle, Security,
        FMPService, FMPServiceError, LLM_THRESHOLD, prefilter_article,
        classify_publisher, select, pg_insert, _,
    ) = _late_imports()

    result = BackfillResult()
    fmp = FMPService()

    # Load symbols
    async with async_session_maker() as session:
        q = (
            select(Security.common_stock_symbol)
            .where(Security.common_stock_symbol.isnot(None))
            .distinct()
            .order_by(Security.common_stock_symbol)
        )
        rows = await session.execute(q)
        symbols = [r[0] for r in rows.all() if r[0]]

    if single_symbol:
        symbols = [s for s in symbols if s.upper() == single_symbol.upper()]
        if not symbols:
            # Allow testing with a symbol not in DB
            symbols = [single_symbol.upper()]

    result.news_symbols_queried = len(symbols)
    logger.info(
        "news backfill: %d symbols, from=%s to=%s, dry_run=%s",
        len(symbols), from_date, to_date, dry_run,
    )

    fetched_at = datetime.now(tz=timezone.utc)

    # Process in small batches so each batch gets more targeted results
    def _chunked(lst, size):
        return [lst[i : i + size] for i in range(0, len(lst), size)]

    all_rows: list[dict] = []
    seen_urls: set[str] = set()

    for chunk in _chunked(symbols, _NEWS_SYMBOL_BATCH_SIZE):
        symbols_str = ",".join(
            fmp._primary_fmp_symbol(s) for s in fmp._normalize_symbols(chunk)
        )

        for page in range(_NEWS_MAX_PAGES):
            params = {
                "symbols": symbols_str,
                "limit": str(_NEWS_LIMIT_PER_PAGE),
                "from": from_date.isoformat(),
                "to": to_date.isoformat(),
                "page": str(page),
            }
            try:
                payload = fmp._request_json("/stable/news/stock", params)
            except FMPServiceError as exc:
                msg = f"FMP news fetch failed (symbols={symbols_str[:40]}, page={page}): {exc}"
                logger.warning(msg)
                result.news_errors.append(msg)
                break

            rows_raw = fmp._as_list(payload)
            result.news_pages_fetched += 1

            if not rows_raw:
                break  # no more pages

            new_on_page = 0
            for row in rows_raw:
                title = fmp._to_str_or_none(row.get("title"))
                url = fmp._to_str_or_none(row.get("url"))
                if not title or not url or url in seen_urls:
                    result.news_articles_skipped += 1
                    continue
                seen_urls.add(url)
                new_on_page += 1

                # Parse symbols
                raw_syms = row.get("symbols")
                if isinstance(raw_syms, list):
                    parsed_syms = [str(s).strip().upper() for s in raw_syms if str(s).strip()]
                elif isinstance(raw_syms, str) and raw_syms.strip():
                    parsed_syms = [s.strip().upper() for s in raw_syms.split(",") if s.strip()]
                else:
                    parsed_syms = []
                if not parsed_syms:
                    single = row.get("symbol")
                    if isinstance(single, str) and single.strip():
                        parsed_syms = [single.strip().upper()]

                summary = fmp._to_str_or_none(row.get("text"))
                source = fmp._to_str_or_none(row.get("site") or row.get("source"))
                published_at = fmp._to_datetime(
                    row.get("publishedDate") or row.get("date") or row.get("timestamp")
                ) or fetched_at

                kw = prefilter_article(title, summary)
                if kw["keyword_score"] >= LLM_THRESHOLD:
                    impact_level = None
                    classified_by = None
                    classified_at_val = None
                else:
                    impact_level = "low"
                    classified_by = "keyword_only"
                    classified_at_val = fetched_at

                all_rows.append({
                    "headline": title,
                    "summary": summary,
                    "source_name": source,
                    "source_url": url,
                    "published_at": published_at,
                    "tagged_symbols": parsed_syms or None,
                    "publisher_section": classify_publisher(source),
                    "fetched_at": fetched_at,
                    "keyword_score": kw["keyword_score"],
                    "matched_categories": kw["matched_categories"] or None,
                    "impact_level": impact_level,
                    "classified_by": classified_by,
                    "classified_at": classified_at_val,
                })

            logger.debug(
                "  chunk=%s page=%d raw=%d new_on_page=%d total_so_far=%d",
                symbols_str[:30], page, len(rows_raw), new_on_page, len(all_rows),
            )

            # If fewer results than limit, we've exhausted this batch
            if len(rows_raw) < _NEWS_LIMIT_PER_PAGE:
                break

    result.news_articles_total = len(all_rows)

    llm_queue = sum(1 for r in all_rows if r["impact_level"] is None)
    low_kw = sum(1 for r in all_rows if r["impact_level"] == "low")
    logger.info(
        "news backfill: total=%d  llm_queue=%d  low_keyword=%d  errors=%d",
        len(all_rows), llm_queue, low_kw, len(result.news_errors),
    )

    if dry_run:
        logger.info("dry_run: skipping DB write (%d rows would be upserted)", len(all_rows))
        return result

    if not all_rows:
        logger.info("news backfill: no articles to insert.")
        return result

    # Check existing URLs for insert/update counts
    batch_urls = [r["source_url"] for r in all_rows]
    async with async_session_maker() as session:
        existing = await session.execute(
            select(NewsArticle.source_url).where(NewsArticle.source_url.in_(batch_urls))
        )
        existing_urls = {r[0] for r in existing.all()}

    result.news_articles_inserted = sum(1 for r in all_rows if r["source_url"] not in existing_urls)
    result.news_articles_updated = len(all_rows) - result.news_articles_inserted

    # Upsert in chunks of 500 to avoid very large single statements
    chunk_size = 500
    for i in range(0, len(all_rows), chunk_size):
        chunk_rows = all_rows[i : i + chunk_size]
        async with async_session_maker() as session:
            stmt = pg_insert(NewsArticle).values(chunk_rows)
            stmt = stmt.on_conflict_do_update(
                index_elements=["source_url"],
                set_={
                    "summary": stmt.excluded.summary,
                    "publisher_section": stmt.excluded.publisher_section,
                    "source_name": stmt.excluded.source_name,
                    "tagged_symbols": stmt.excluded.tagged_symbols,
                    "fetched_at": stmt.excluded.fetched_at,
                    "keyword_score": stmt.excluded.keyword_score,
                    "matched_categories": stmt.excluded.matched_categories,
                    # Only update impact fields if the incoming row has a value
                    # (don't overwrite existing LLM classifications with keyword_only)
                },
            )
            await session.execute(stmt)
            await session.commit()
        logger.info(
            "news backfill: upserted chunk %d/%d (%d rows)",
            i // chunk_size + 1, (len(all_rows) + chunk_size - 1) // chunk_size, len(chunk_rows),
        )

    logger.info(
        "news backfill complete: inserted=%d updated=%d",
        result.news_articles_inserted, result.news_articles_updated,
    )
    return result


# ---------------------------------------------------------------------------
# SEC filings backfill
# ---------------------------------------------------------------------------

async def _backfill_sec(
    *,
    lookback_days: int,
    single_symbol: str | None,
    dry_run: bool,
) -> BackfillResult:
    (
        *_, classify_recent_sec_filings,
    ) = _late_imports()

    result = BackfillResult()

    if dry_run:
        logger.info(
            "dry_run: would call classify_recent_sec_filings(lookback_days=%d)", lookback_days
        )
        return result

    symbol_limit: int | None = None
    if single_symbol:
        logger.info("sec backfill: limiting to symbol=%s", single_symbol)
        symbol_limit = 1

    logger.info("sec backfill: lookback_days=%d", lookback_days)
    sec_result = await classify_recent_sec_filings(
        lookback_days=lookback_days,
        symbol_limit=symbol_limit,
    )

    result.sec_symbols_processed = sec_result.symbols_processed
    result.sec_filings_classified = sec_result.filings_classified
    result.sec_filings_skipped = sec_result.filings_skipped_existing
    result.sec_errors = sec_result.errors

    logger.info(
        "sec backfill complete: symbols=%d classified=%d skipped_existing=%d errors=%d",
        result.sec_symbols_processed,
        result.sec_filings_classified,
        result.sec_filings_skipped,
        result.sec_errors,
    )
    return result


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def _run(args: argparse.Namespace) -> int:
    from_date = date.today() - timedelta(days=args.days)
    to_date = date.today()

    do_news = not args.sec_only
    do_sec = not args.news_only

    news_result = BackfillResult()
    sec_result = BackfillResult()

    if do_news:
        print(f"\n{'='*60}")
        print(f"NEWS BACKFILL  ({args.days} days back, from {from_date} to {to_date})")
        print(f"{'='*60}")
        news_result = await _backfill_news(
            from_date=from_date,
            to_date=to_date,
            single_symbol=args.symbol,
            dry_run=args.dry_run,
        )

    if do_sec:
        print(f"\n{'='*60}")
        print(f"SEC FILINGS BACKFILL  ({args.days} days back)")
        print(f"{'='*60}")
        sec_result = await _backfill_sec(
            lookback_days=args.days,
            single_symbol=args.symbol,
            dry_run=args.dry_run,
        )

    print(f"\n{'='*60}")
    print("SUMMARY")
    print(f"{'='*60}")
    if do_news:
        print(
            f"  News:  symbols={news_result.news_symbols_queried}"
            f"  pages={news_result.news_pages_fetched}"
            f"  total={news_result.news_articles_total}"
            f"  inserted={news_result.news_articles_inserted}"
            f"  updated={news_result.news_articles_updated}"
            f"  errors={len(news_result.news_errors)}"
        )
        if news_result.news_errors:
            print("  News errors (first 5):")
            for e in news_result.news_errors[:5]:
                print(f"    - {e}")
    if do_sec:
        print(
            f"  SEC:   symbols={sec_result.sec_symbols_processed}"
            f"  classified={sec_result.sec_filings_classified}"
            f"  skipped_existing={sec_result.sec_filings_skipped}"
            f"  errors={sec_result.sec_errors}"
        )
    if args.dry_run:
        print("\n  [DRY RUN — no data was written to the database]")
    else:
        pending_news = (
            news_result.news_articles_total
            - sum(
                1 for _ in range(news_result.news_articles_total)
                if False  # placeholder — actual count logged above
            )
        )
        print("\n  Next step: python scripts/backfill_classify.py")
    print()
    return 0


def main() -> int:
    _load_env()

    parser = argparse.ArgumentParser(
        description="Backfill historical news and SEC filings from FMP.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--news-only", action="store_true",
        help="Only fetch news (skip SEC filings).",
    )
    parser.add_argument(
        "--sec-only", action="store_true",
        help="Only fetch SEC filings (skip news).",
    )
    parser.add_argument(
        "--days", type=int, default=90,
        help="Lookback window in days (default: 90).",
    )
    parser.add_argument(
        "--symbol", metavar="TICKER",
        help="Limit to a single common-stock symbol (useful for testing).",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Print what would be fetched/inserted without writing to the DB.",
    )

    args = parser.parse_args()

    if args.news_only and args.sec_only:
        parser.error("--news-only and --sec-only are mutually exclusive.")

    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
