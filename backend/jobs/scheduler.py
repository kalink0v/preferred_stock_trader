"""
Background scheduler for recurring jobs.

Step 17.8: schedule price fetch every 5 minutes during market hours.
"""

from __future__ import annotations

import logging
import os
from dataclasses import asdict
from datetime import datetime, time
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from jobs.fetch_dividends import fetch_and_store_dividends_daily
from jobs.fetch_etf_holdings import fetch_and_store_all_tracked_etf_holdings
from jobs.fetch_prices import fetch_and_store_prices_for_universe

logger = logging.getLogger(__name__)

EASTERN_TZ = ZoneInfo("America/New_York")
MARKET_OPEN = time(hour=9, minute=30)
MARKET_CLOSE = time(hour=16, minute=0)

_scheduler: AsyncIOScheduler | None = None


def _has_fmp_api_key() -> bool:
    return bool((os.getenv("FMP_API_KEY") or "").strip())


def _is_market_hours(now_et: datetime) -> bool:
    # Monday=0 ... Sunday=6
    if now_et.weekday() >= 5:
        return False
    local_time = now_et.time()
    return MARKET_OPEN <= local_time <= MARKET_CLOSE


async def run_scheduled_price_fetch(*, force_run: bool = False) -> None:
    if not _has_fmp_api_key():
        logger.warning("Skipping scheduled price fetch: FMP_API_KEY is not configured.")
        return

    now_et = datetime.now(EASTERN_TZ)
    if not force_run and not _is_market_hours(now_et):
        logger.info("Skipping scheduled price fetch outside market hours: %s", now_et.isoformat())
        return

    result = await fetch_and_store_prices_for_universe()
    logger.info(
        "Scheduled price fetch completed: requested=%s fetched=%s stored=%s missing=%s recalculated=%s",
        result.requested_symbols,
        result.fetched_quotes,
        result.stored_quotes,
        len(result.missing_symbols),
        result.recalculation_symbols,
    )
    if result.errors:
        logger.warning("Scheduled price fetch had %s errors (sample=%s)", len(result.errors), result.errors[:5])
    logger.debug("Scheduled price fetch full result: %s", asdict(result))


async def run_scheduled_dividend_fetch(
    *,
    symbol_limit: int | None = None,
    per_symbol_limit: int = 24,
) -> None:
    if not _has_fmp_api_key():
        logger.warning("Skipping scheduled dividend fetch: FMP_API_KEY is not configured.")
        return

    result = await fetch_and_store_dividends_daily(
        symbol_limit=symbol_limit,
        per_symbol_limit=per_symbol_limit,
    )
    logger.info(
        "Scheduled dividend fetch completed: requested=%s processed=%s inserted=%s updated=%s failed=%s empty=%s recalculated=%s",
        result.requested_symbols,
        result.processed_symbols,
        result.inserted_rows,
        result.updated_rows,
        result.failed_symbols,
        result.empty_symbols,
        result.recalculation_symbols,
    )
    if result.errors:
        logger.warning(
            "Scheduled dividend fetch had %s errors (sample=%s)",
            len(result.errors),
            result.errors[:5],
        )


async def run_scheduled_etf_holdings_fetch() -> None:
    """
    Fetch and store ETF holdings for all tracked ETFs.

    PFF is always fetched via the iShares scraper (no FMP key required).
    The remaining 13 ETFs are fetched via FMP and are skipped if FMP_API_KEY
    is not configured (logged at INFO level, not as errors).
    """
    result = await fetch_and_store_all_tracked_etf_holdings()
    logger.info(
        "Scheduled ETF holdings fetch completed: requested=%s processed=%s failed=%s "
        "fetched=%s matched=%s inserted=%s updated=%s unmatched=%s errors=%s",
        result.requested_etfs,
        result.processed_etfs,
        result.failed_etfs,
        result.fetched_rows,
        result.matched_rows,
        result.inserted_rows,
        result.updated_rows,
        len(result.unmatched_symbols),
        len(result.errors),
    )
    if result.errors:
        logger.warning(
            "Scheduled ETF holdings fetch had %s errors (sample=%s)",
            len(result.errors),
            result.errors[:5],
        )
    logger.debug("Scheduled ETF holdings fetch full result: %s", asdict(result))


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        return

    _scheduler = AsyncIOScheduler(timezone=EASTERN_TZ)
    has_fmp_key = _has_fmp_api_key()

    # ETF holdings: always scheduled — PFF uses the iShares scraper (no FMP key needed).
    # The other 13 ETFs are silently skipped inside the job when FMP key is absent.
    _scheduler.add_job(
        run_scheduled_etf_holdings_fetch,
        trigger=CronTrigger(day_of_week="mon-fri", hour=6, minute=0, timezone=EASTERN_TZ),
        id="fetch_etf_holdings_daily",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=600,
    )

    if has_fmp_key:
        _scheduler.add_job(
            run_scheduled_price_fetch,
            trigger=CronTrigger(day_of_week="mon-fri", minute="*/5", timezone=EASTERN_TZ),
            id="fetch_prices_market_hours",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=120,
        )
        _scheduler.add_job(
            run_scheduled_dividend_fetch,
            trigger=CronTrigger(day_of_week="mon-fri", hour=7, minute=30, timezone=EASTERN_TZ),
            id="fetch_dividends_daily",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=600,
        )
    else:
        logger.warning(
            "APScheduler startup: FMP_API_KEY is not configured; "
            "price and dividend jobs are not scheduled. "
            "ETF holdings job will run for PFF (iShares scraper) only."
        )

    _scheduler.start()
    fmp_jobs = (
        "fetch_prices_market_hours every 5 min (market-hours guarded), "
        "fetch_dividends_daily at 7:30 AM ET weekdays, "
    ) if has_fmp_key else "(FMP jobs disabled — no FMP_API_KEY) "
    fmp_etf_note = " + remaining ETFs via FMP" if has_fmp_key else ""
    logger.info(
        "APScheduler started: %s"
        "fetch_etf_holdings_daily at 6:00 AM ET weekdays "
        "(PFF via iShares, PGX/PGF/VRP via Invesco%s).",
        fmp_jobs,
        fmp_etf_note,
    )


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is None:
        return
    _scheduler.shutdown(wait=False)
    _scheduler = None
    logger.info("APScheduler stopped.")
