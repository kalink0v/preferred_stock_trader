"""
Background scheduler for recurring jobs.

Step 17.8: schedule price fetch every 5 minutes during market hours.
Step 24.5: add news fetch every 5 min (7 days/week) and publisher scout
           at 09:00/13:00/17:00 ET weekdays.
Step 25.7: add earnings calendar fetch daily at 7:00 AM ET weekdays.
"""

from __future__ import annotations

import logging
import os
from dataclasses import asdict
from datetime import datetime, time
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from jobs.classify_news import classify_unprocessed_news
from jobs.classify_sec_filings import classify_recent_sec_filings
from jobs.fetch_dividends import fetch_and_store_dividends_daily
from jobs.fetch_earnings import fetch_and_store_earnings
from jobs.fetch_etf_holdings import fetch_and_store_all_tracked_etf_holdings
from jobs.fetch_news import fetch_and_store_news
from jobs.fetch_prices import fetch_and_store_prices_for_universe
from jobs.scout_news_publishers import scout_news_publishers

logger = logging.getLogger(__name__)

EASTERN_TZ = ZoneInfo("America/New_York")
MARKET_OPEN = time(hour=9, minute=30)
MARKET_CLOSE = time(hour=16, minute=0)

_scheduler: AsyncIOScheduler | None = None


def _has_fmp_api_key() -> bool:
    return bool((os.getenv("FMP_API_KEY") or "").strip())


def _has_llm_api_key() -> bool:
    return bool((os.getenv("LLM_API_KEY") or "").strip())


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


async def run_scheduled_earnings_fetch() -> None:
    """Fetch upcoming earnings calendar from FMP and update next_report_date / eps fields."""
    if not _has_fmp_api_key():
        logger.warning("Skipping scheduled earnings fetch: FMP_API_KEY is not configured.")
        return

    result = await fetch_and_store_earnings()
    logger.info(
        "Scheduled earnings fetch completed: calendar_rows=%s symbols_matched=%s "
        "securities_updated=%s eps_backfilled=%s errors=%s",
        result.calendar_rows_fetched,
        result.symbols_matched,
        result.securities_updated,
        result.eps_backfilled,
        len(result.errors),
    )
    if result.errors:
        logger.warning(
            "Scheduled earnings fetch had %s errors (sample=%s)",
            len(result.errors),
            result.errors[:5],
        )


async def run_scheduled_news_fetch() -> None:
    """Fetch latest FMP stock news for all DB symbols and upsert to news_articles."""
    if not _has_fmp_api_key():
        logger.warning("Skipping scheduled news fetch: FMP_API_KEY is not configured.")
        return

    result = await fetch_and_store_news()
    logger.info(
        "Scheduled news fetch completed: symbols=%s fetched=%s new=%s updated=%s skipped=%s errors=%s",
        result.symbols_queried,
        result.articles_fetched,
        result.articles_inserted,
        result.articles_updated,
        result.articles_skipped,
        len(result.errors),
    )
    if result.errors:
        logger.warning(
            "Scheduled news fetch had %s errors (sample=%s)",
            len(result.errors),
            result.errors[:3],
        )


async def run_scheduled_news_classify() -> None:
    """Classify unprocessed news articles (keyword_score >= 3) using LLM."""
    if not _has_llm_api_key():
        logger.info("Skipping scheduled news classify: LLM_API_KEY is not configured.")
        return

    result = await classify_unprocessed_news()
    if result.skipped_no_llm_key:
        return
    logger.info(
        "Scheduled news classify completed: processed=%d high=%d medium=%d low=%d errors=%d avg_latency=%.0fms tokens=%d",
        result.articles_processed,
        result.high,
        result.medium,
        result.low,
        result.errors,
        result.avg_latency_ms,
        result.total_tokens_used,
    )
    if result.error_messages:
        logger.warning(
            "Scheduled news classify had %d errors (sample=%s)",
            result.errors,
            result.error_messages[:3],
        )


async def run_scheduled_sec_filings_classify() -> None:
    """Fetch and classify recent SEC filings (8-K, 424B5) for all DB symbols."""
    if not _has_fmp_api_key():
        logger.info("Skipping scheduled SEC filing classify: FMP_API_KEY is not configured.")
        return

    result = await classify_recent_sec_filings()
    logger.info(
        "Scheduled SEC filing classify completed: symbols=%d fetched=%d classified=%d "
        "skipped=%d high=%d medium=%d low=%d errors=%d",
        result.symbols_processed,
        result.filings_fetched,
        result.filings_classified,
        result.filings_skipped_existing,
        result.high,
        result.medium,
        result.low,
        result.errors,
    )
    if result.error_messages:
        logger.warning(
            "Scheduled SEC filing classify had %d errors (sample=%s)",
            result.errors,
            result.error_messages[:3],
        )


async def run_scheduled_news_scout() -> None:
    if not _has_fmp_api_key():
        logger.warning("Skipping scheduled news scout: FMP_API_KEY is not configured.")
        return

    result = await scout_news_publishers()
    logger.info(
        "Scheduled news scout completed: fetched=%s sites=%s classified=%s unclassified=%s upserted=%s errors=%s",
        result.articles_fetched,
        result.sites_seen,
        result.sites_classified,
        result.sites_unclassified,
        result.upserted,
        len(result.errors),
    )
    if result.errors:
        logger.warning(
            "Scheduled news scout had %s errors (sample=%s)",
            len(result.errors),
            result.errors[:3],
        )


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        return

    _scheduler = AsyncIOScheduler(timezone=EASTERN_TZ)
    has_fmp_key = _has_fmp_api_key()

    # ETF holdings daily: DISABLED to avoid scraping on every backend restart (ban risk).
    # Re-enable when ready: uncomment the add_job block and the log line below.
    # _scheduler.add_job(
    #     run_scheduled_etf_holdings_fetch,
    #     trigger=CronTrigger(day_of_week="mon-fri", hour=6, minute=0, timezone=EASTERN_TZ),
    #     id="fetch_etf_holdings_daily",
    #     replace_existing=True,
    #     coalesce=True,
    #     max_instances=1,
    #     misfire_grace_time=600,
    # )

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
            run_scheduled_earnings_fetch,
            trigger=CronTrigger(day_of_week="mon-fri", hour=7, minute=0, timezone=EASTERN_TZ),
            id="fetch_earnings_daily",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=600,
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
        # News fetch: every 5 minutes, 7 days/week — news is published on weekends too
        _scheduler.add_job(
            run_scheduled_news_fetch,
            trigger=CronTrigger(minute="*/5", timezone=EASTERN_TZ),
            id="fetch_news_5min",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=120,
        )
        # Publisher scout: 3× per day at market open, midday, near-close (weekdays only)
        _scheduler.add_job(
            run_scheduled_news_scout,
            trigger=CronTrigger(day_of_week="mon-fri", hour="9,13,17", minute=0, timezone=EASTERN_TZ),
            id="scout_news_publishers_3x",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=300,
        )
        # SEC filing classification: once daily at 8:00 AM ET weekdays
        _scheduler.add_job(
            run_scheduled_sec_filings_classify,
            trigger=CronTrigger(day_of_week="mon-fri", hour=8, minute=0, timezone=EASTERN_TZ),
            id="classify_sec_filings_daily",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=1800,
        )

    # News LLM classification: every 5 min offset by 2 min from news fetch.
    # Runs independently of FMP key; guarded by LLM_API_KEY inside the job.
    if _has_llm_api_key():
        _scheduler.add_job(
            run_scheduled_news_classify,
            trigger=CronTrigger(minute="2-59/5", timezone=EASTERN_TZ),
            id="classify_news_5min",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=120,
        )
    else:
        logger.info(
            "APScheduler startup: LLM_API_KEY is not configured; "
            "news classification job is not scheduled."
        )

    _scheduler.start()
    fmp_jobs = (
        "fetch_earnings_daily at 7:00 AM ET weekdays, "
        "fetch_prices_market_hours every 5 min (market-hours guarded), "
        "fetch_dividends_daily at 7:30 AM ET weekdays, "
        "fetch_news_5min every 5 min (7 days/week), "
        "scout_news_publishers_3x at 09:00/13:00/17:00 ET weekdays, "
        "classify_sec_filings_daily at 08:00 AM ET weekdays. "
    ) if has_fmp_key else "(FMP jobs disabled — no FMP_API_KEY) "
    llm_job = "classify_news_5min every 5 min (offset +2 min). " if _has_llm_api_key() else "(LLM classify disabled — no LLM_API_KEY) "
    logger.info("APScheduler started: %s%s(fetch_etf_holdings_daily disabled.)", fmp_jobs, llm_job)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is None:
        return
    _scheduler.shutdown(wait=False)
    _scheduler = None
    logger.info("APScheduler stopped.")
