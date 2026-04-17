"""
Background scheduler for recurring jobs.

Step 17.8: schedule price fetch every 5 minutes during market hours.
Step 24.5: add news fetch every 5 min (7 days/week) and publisher scout
           at 09:00/13:00/17:00 ET weekdays.
Step 25.7: add earnings calendar fetch daily at 7:00 AM ET weekdays.
"""

from __future__ import annotations

import asyncio
import logging
import time as _time
from dataclasses import asdict
from datetime import datetime, time
from zoneinfo import ZoneInfo

from config import settings
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from jobs.classify_news import classify_unprocessed_news
from jobs.generate_pre_market_report import generate_pre_market_report
from jobs.run_stocksorters import run_stocksorters
from jobs.scrape_ipo_listings import scrape_ipo_listings
from jobs.classify_sec_filings import classify_recent_sec_filings
from jobs.poll_edgar_rss import poll_edgar_rss
from jobs.sync_cik_mappings import sync_cik_mappings
from jobs.send_alert_emails import send_alert_emails
from jobs.post_discord_alerts import post_discord_alerts
from jobs.post_twitter_alerts import post_twitter_alerts
from jobs.send_price_alerts import send_price_alerts
from jobs.fetch_dividends import fetch_and_store_dividends_daily
from jobs.fetch_earnings import fetch_and_store_earnings
from jobs.dedupe_pff_etf_holdings import dedupe_pff_etf_holdings
from jobs.fetch_etf_holdings import fetch_and_store_all_tracked_etf_holdings
from jobs.fetch_news import fetch_and_store_news
from jobs.fetch_prices import fetch_and_store_prices_for_universe
from jobs.monitor_data_freshness import run_freshness_monitor
from jobs.scout_news_publishers import scout_news_publishers
from services.fmp_service import TransientAPIError
from services.job_log import job_log
from services.retry import with_retries

logger = logging.getLogger(__name__)

EASTERN_TZ = ZoneInfo("America/New_York")
MARKET_OPEN = time(hour=9, minute=30)
MARKET_CLOSE = time(hour=16, minute=0)

_scheduler: AsyncIOScheduler | None = None
_JOB_TIMEOUTS: dict[str, float] = {
    "price_fetch": 300.0,
    "dividend_fetch": 600.0,
    "earnings_fetch": 600.0,
    "news_fetch": 300.0,
    "news_scout": 300.0,
    "news_classify": 300.0,
    "sec_filings_classify": 1200.0,
    "edgar_rss_poll": 90.0,
    "sync_cik_mappings": 60.0,
    "etf_holdings_fetch": 600.0,
    "job_log_purge": 60.0,
    "freshness_monitor": 30.0,
    "ipo_scrape": 600.0,
    "send_alert_emails": 300.0,
    "send_price_alerts": 300.0,
    "pff_holdings_dedupe": 120.0,
    "run_stocksorters": 180.0,  # Phase 2: behavioral + event-driven sorters add DB load
    "post_twitter_alerts": 120.0,
    "post_discord_alerts": 120.0,
    "generate_pre_market_report": 300.0,
}


def _has_fmp_api_key() -> bool:
    return bool((settings.fmp_api_key or "").strip())


def _has_llm_api_key() -> bool:
    return bool((settings.llm_api_key or "").strip())


def _has_resend_api_key() -> bool:
    return bool((settings.resend_api_key or "").strip())


def _has_twitter_credentials() -> bool:
    return all([
        (settings.twitter_api_key or "").strip(),
        (settings.twitter_api_secret or "").strip(),
        (settings.twitter_access_token or "").strip(),
        (settings.twitter_access_token_secret or "").strip(),
    ])


def _has_discord_alerts_webhook() -> bool:
    return bool((settings.discord_webhook_alerts or "").strip())


def _has_qol_credentials() -> bool:
    return bool(
        (settings.qol_username or "").strip()
        and (settings.qol_password or "").strip()
    )


def _is_market_hours(now_et: datetime) -> bool:
    # Monday=0 ... Sunday=6
    if now_et.weekday() >= 5:
        return False
    local_time = now_et.time()
    return MARKET_OPEN <= local_time <= MARKET_CLOSE


async def _with_timeout(coro, job_name: str):
    """Wrap an awaitable with the configured timeout for this job."""
    timeout = _JOB_TIMEOUTS.get(job_name, 600.0)
    try:
        return await asyncio.wait_for(coro, timeout=timeout)
    except asyncio.TimeoutError:
        logger.error(
            "Job '%s' timed out after %.0f seconds - cancelled.",
            job_name,
            timeout,
        )
        raise


async def run_scheduled_price_fetch(*, force_run: bool = False) -> None:
    if not _has_fmp_api_key():
        logger.warning("Skipping scheduled price fetch: FMP_API_KEY is not configured.")
        await job_log.record("price_fetch", "scheduled", "skipped", {"reason": "no FMP_API_KEY"})
        return

    now_et = datetime.now(EASTERN_TZ)
    if not force_run and not _is_market_hours(now_et):
        logger.info("Skipping scheduled price fetch outside market hours: %s", now_et.isoformat())
        await job_log.record("price_fetch", "scheduled", "skipped", {"reason": "outside market hours"})
        return

    t0 = _time.monotonic()
    try:
        result = await _with_timeout(
            with_retries(
                fetch_and_store_prices_for_universe,
                max_retries=2,
                backoff_delays=[5.0, 15.0],
                retryable_exceptions=(TransientAPIError,),
                on_retry=lambda attempt, exc: logger.warning(
                    "Price fetch retry %d/2 after transient error: %s",
                    attempt,
                    exc,
                ),
            ),
            "price_fetch",
        )
    except asyncio.TimeoutError:
        await job_log.record("price_fetch", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("price_fetch", "scheduled", "error", {}, error_message=str(exc))
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
    logger.info(
        "Scheduled price fetch completed: requested=%s fetched=%s stored=%s "
        "missing=%s yahoo_fallback=%s recalculated=%s",
        result.requested_symbols,
        result.fetched_quotes,
        result.stored_quotes,
        len(result.missing_symbols),
        result.yahoo_fetched,
        result.recalculation_symbols,
    )
    if result.errors:
        logger.warning("Scheduled price fetch had %s errors (sample=%s)", len(result.errors), result.errors[:5])
    if result.yahoo_errors:
        logger.warning("Scheduled price fetch Yahoo fallback errors: %s", result.yahoo_errors[:5])
    logger.debug("Scheduled price fetch full result: %s", asdict(result))
    await job_log.record(
        "price_fetch", "scheduled",
        "error" if result.errors else "ok",
        {
            "requested": result.requested_symbols,
            "fetched": result.fetched_quotes,
            "stored": result.stored_quotes,
            "missing": len(result.missing_symbols),
            "yahoo_fetched": result.yahoo_fetched,
            "recalculated": result.recalculation_symbols,
            "errors": len(result.errors),
        },
        duration_ms=duration_ms,
        error_message=result.errors[0] if result.errors else None,
    )


async def run_scheduled_dividend_fetch(
    *,
    symbol_limit: int | None = None,
    per_symbol_limit: int = 24,
) -> None:
    if not _has_fmp_api_key():
        logger.warning("Skipping scheduled dividend fetch: FMP_API_KEY is not configured.")
        await job_log.record("dividend_fetch", "scheduled", "skipped", {"reason": "no FMP_API_KEY"})
        return

    t0 = _time.monotonic()
    try:
        result = await _with_timeout(
            with_retries(
                fetch_and_store_dividends_daily,
                symbol_limit=symbol_limit,
                per_symbol_limit=per_symbol_limit,
                max_retries=3,
                backoff_delays=[10.0, 30.0, 60.0],
                retryable_exceptions=(TransientAPIError,),
                on_retry=lambda attempt, exc: logger.warning(
                    "Dividend fetch retry %d/3 after transient error: %s",
                    attempt,
                    exc,
                ),
            ),
            "dividend_fetch",
        )
    except asyncio.TimeoutError:
        await job_log.record("dividend_fetch", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("dividend_fetch", "scheduled", "error", {}, error_message=str(exc))
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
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
    await job_log.record(
        "dividend_fetch", "scheduled",
        "error" if result.errors else "ok",
        {
            "requested": result.requested_symbols,
            "processed": result.processed_symbols,
            "inserted": result.inserted_rows,
            "updated": result.updated_rows,
            "failed": result.failed_symbols,
            "empty": result.empty_symbols,
            "recalculated": result.recalculation_symbols,
            "errors": len(result.errors),
        },
        duration_ms=duration_ms,
        error_message=result.errors[0] if result.errors else None,
    )


async def run_scheduled_etf_holdings_fetch() -> None:
    """
    Fetch and store ETF holdings for all tracked ETFs.

    PFF is always fetched via the iShares scraper (no FMP key required).
    The remaining 13 ETFs are fetched via FMP and are skipped if FMP_API_KEY
    is not configured (logged at INFO level, not as errors).
    """
    t0 = _time.monotonic()
    try:
        result = await _with_timeout(
            fetch_and_store_all_tracked_etf_holdings(),
            "etf_holdings_fetch",
        )
    except asyncio.TimeoutError:
        await job_log.record("etf_holdings_fetch", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("etf_holdings_fetch", "scheduled", "error", {}, error_message=str(exc))
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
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
    await job_log.record(
        "etf_holdings_fetch", "scheduled",
        "error" if result.errors else "ok",
        {
            "requested_etfs": result.requested_etfs,
            "processed_etfs": result.processed_etfs,
            "failed_etfs": result.failed_etfs,
            "fetched_rows": result.fetched_rows,
            "inserted": result.inserted_rows,
            "updated": result.updated_rows,
            "errors": len(result.errors),
        },
        duration_ms=duration_ms,
        error_message=result.errors[0] if result.errors else None,
    )


async def run_scheduled_dedupe_pff_etf_holdings() -> None:
    """Remove duplicate PFF holding rows per preferred ticker (per snapshot_date)."""
    t0 = _time.monotonic()
    try:
        result = await _with_timeout(
            dedupe_pff_etf_holdings(),
            "pff_holdings_dedupe",
        )
    except asyncio.TimeoutError:
        await job_log.record("pff_holdings_dedupe", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("pff_holdings_dedupe", "scheduled", "error", {}, error_message=str(exc))
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
    await job_log.record(
        "pff_holdings_dedupe",
        "scheduled",
        "ok",
        {
            "snapshot_dates_checked": result.snapshot_dates_checked,
            "duplicate_groups_found": result.duplicate_groups_found,
            "rows_deleted": result.rows_deleted,
            "deleted_row_ids_sample": result.deleted_row_ids[:50],
        },
        duration_ms=duration_ms,
    )


async def run_scheduled_earnings_fetch() -> None:
    """Fetch upcoming earnings calendar from FMP and update next_report_date / eps fields."""
    if not _has_fmp_api_key():
        logger.warning("Skipping scheduled earnings fetch: FMP_API_KEY is not configured.")
        await job_log.record("earnings_fetch", "scheduled", "skipped", {"reason": "no FMP_API_KEY"})
        return

    t0 = _time.monotonic()
    try:
        result = await _with_timeout(
            with_retries(
                fetch_and_store_earnings,
                max_retries=3,
                backoff_delays=[10.0, 30.0, 60.0],
                retryable_exceptions=(TransientAPIError,),
                on_retry=lambda attempt, exc: logger.warning(
                    "Earnings fetch retry %d/3 after transient error: %s",
                    attempt,
                    exc,
                ),
            ),
            "earnings_fetch",
        )
    except asyncio.TimeoutError:
        await job_log.record("earnings_fetch", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("earnings_fetch", "scheduled", "error", {}, error_message=str(exc))
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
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
    await job_log.record(
        "earnings_fetch", "scheduled",
        "error" if result.errors else "ok",
        {
            "calendar_rows": result.calendar_rows_fetched,
            "matched": result.symbols_matched,
            "updated": result.securities_updated,
            "eps_backfilled": result.eps_backfilled,
            "errors": len(result.errors),
        },
        duration_ms=duration_ms,
        error_message=result.errors[0] if result.errors else None,
    )


async def run_scheduled_news_fetch() -> None:
    """Fetch latest FMP stock news for all DB symbols and upsert to news_articles."""
    if not _has_fmp_api_key():
        logger.warning("Skipping scheduled news fetch: FMP_API_KEY is not configured.")
        await job_log.record("news_fetch", "scheduled", "skipped", {"reason": "no FMP_API_KEY"})
        return

    t0 = _time.monotonic()
    try:
        result = await _with_timeout(
            with_retries(
                fetch_and_store_news,
                max_retries=2,
                backoff_delays=[5.0, 15.0],
                retryable_exceptions=(TransientAPIError,),
                on_retry=lambda attempt, exc: logger.warning(
                    "News fetch retry %d/2 after transient error: %s",
                    attempt,
                    exc,
                ),
            ),
            "news_fetch",
        )
    except asyncio.TimeoutError:
        await job_log.record("news_fetch", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("news_fetch", "scheduled", "error", {}, error_message=str(exc))
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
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
    await job_log.record(
        "news_fetch", "scheduled",
        "error" if result.errors else "ok",
        {
            "symbols": result.symbols_queried,
            "fetched": result.articles_fetched,
            "inserted": result.articles_inserted,
            "updated": result.articles_updated,
            "skipped": result.articles_skipped,
            "errors": len(result.errors),
        },
        duration_ms=duration_ms,
        error_message=result.errors[0] if result.errors else None,
    )


async def run_scheduled_news_classify() -> None:
    """
    Classify unprocessed news articles (keyword_score >= 3) using LLM.

    Intentionally no scheduler-level retry: llm_classifier._call_llm() already
    performs retries with backoff for transient provider failures.
    """
    if not _has_llm_api_key():
        logger.info("Skipping scheduled news classify: LLM_API_KEY is not configured.")
        await job_log.record("news_classify", "scheduled", "skipped", {"reason": "no LLM_API_KEY"})
        return

    t0 = _time.monotonic()
    try:
        result = await _with_timeout(classify_unprocessed_news(), "news_classify")
    except asyncio.TimeoutError:
        await job_log.record("news_classify", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("news_classify", "scheduled", "error", {}, error_message=str(exc))
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
    if result.skipped_no_llm_key:
        await job_log.record("news_classify", "scheduled", "skipped", {"reason": "no LLM_API_KEY"})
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
    await job_log.record(
        "news_classify", "scheduled",
        "error" if result.errors else "ok",
        {
            "processed": result.articles_processed,
            "high": result.high,
            "medium": result.medium,
            "low": result.low,
            "tokens": result.total_tokens_used,
            "avg_latency_ms": round(result.avg_latency_ms),
            "errors": result.errors,
        },
        duration_ms=duration_ms,
        error_message=result.error_messages[0] if result.error_messages else None,
    )


async def run_scheduled_edgar_rss_poll() -> None:
    """
    Poll EDGAR Atom feeds and classify any new filings from tracked issuers.

    Runs every 2 minutes during extended market hours (Mon-Fri 6AM-8PM ET).
    No FMP calls — only 3 lightweight EDGAR HTTP requests per run.
    """
    t0 = _time.monotonic()
    try:
        result = await _with_timeout(poll_edgar_rss(), "edgar_rss_poll")
    except asyncio.TimeoutError:
        await job_log.record("edgar_rss_poll", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("edgar_rss_poll", "scheduled", "error", {}, error_message=str(exc))
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
    logger.info(
        "Scheduled EDGAR RSS poll completed: feeds=%d entries=%d matched=%d skipped=%d "
        "classified=%d high=%d medium=%d low=%d errors=%d",
        result.feeds_fetched,
        result.entries_parsed,
        result.entries_matched_cik,
        result.entries_skipped_existing,
        result.filings_classified,
        result.high,
        result.medium,
        result.low,
        result.errors,
    )
    if result.error_messages:
        logger.warning(
            "Scheduled EDGAR RSS poll had %d errors (sample=%s)",
            result.errors,
            result.error_messages[:3],
        )
    await job_log.record(
        "edgar_rss_poll", "scheduled",
        "error" if result.errors else "ok",
        {
            "feeds": result.feeds_fetched,
            "entries": result.entries_parsed,
            "matched": result.entries_matched_cik,
            "skipped_existing": result.entries_skipped_existing,
            "classified": result.filings_classified,
            "high": result.high,
            "medium": result.medium,
            "low": result.low,
            "errors": result.errors,
        },
        duration_ms=duration_ms,
        error_message=result.error_messages[0] if result.error_messages else None,
    )


async def run_scheduled_sync_cik_mappings() -> None:
    """Daily job to refresh securities.cik from SEC's company_tickers.json."""
    t0 = _time.monotonic()
    try:
        result = await _with_timeout(sync_cik_mappings(), "sync_cik_mappings")
    except asyncio.TimeoutError:
        await job_log.record("sync_cik_mappings", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("sync_cik_mappings", "scheduled", "error", {}, error_message=str(exc))
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
    logger.info(
        "Scheduled CIK sync completed: sec_tickers=%d checked=%d updated=%d already_set=%d not_found=%d errors=%d",
        result.tickers_in_sec_file,
        result.symbols_checked,
        result.symbols_updated,
        result.symbols_already_set,
        result.symbols_not_found,
        len(result.errors),
    )
    await job_log.record(
        "sync_cik_mappings", "scheduled",
        "error" if result.errors else "ok",
        {
            "sec_tickers": result.tickers_in_sec_file,
            "checked": result.symbols_checked,
            "updated": result.symbols_updated,
            "already_set": result.symbols_already_set,
            "not_found": result.symbols_not_found,
            "errors": len(result.errors),
        },
        duration_ms=duration_ms,
        error_message=result.errors[0] if result.errors else None,
    )


async def run_scheduled_sec_filings_classify() -> None:
    """
    Fetch and classify recent SEC filings (8-K, 424B5) for all DB symbols.

    Intentionally no scheduler-level retry: filing fetch/classification already
    handles errors per-symbol and classifier-level retries internally.
    """
    if not _has_fmp_api_key():
        logger.info("Skipping scheduled SEC filing classify: FMP_API_KEY is not configured.")
        await job_log.record("sec_filings_classify", "scheduled", "skipped", {"reason": "no FMP_API_KEY"})
        return

    t0 = _time.monotonic()
    try:
        result = await _with_timeout(classify_recent_sec_filings(), "sec_filings_classify")
    except asyncio.TimeoutError:
        await job_log.record("sec_filings_classify", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("sec_filings_classify", "scheduled", "error", {}, error_message=str(exc))
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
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
    await job_log.record(
        "sec_filings_classify", "scheduled",
        "error" if result.errors else "ok",
        {
            "symbols": result.symbols_processed,
            "fetched": result.filings_fetched,
            "classified": result.filings_classified,
            "skipped_existing": result.filings_skipped_existing,
            "high": result.high,
            "medium": result.medium,
            "low": result.low,
            "errors": result.errors,
        },
        duration_ms=duration_ms,
        error_message=result.error_messages[0] if result.error_messages else None,
    )


async def run_scheduled_send_alert_emails() -> None:
    """Send alert emails for recently classified news and SEC filings."""
    if not _has_resend_api_key():
        logger.debug("Skipping send_alert_emails: RESEND_API_KEY is not configured.")
        return

    t0 = _time.monotonic()
    try:
        result = await _with_timeout(send_alert_emails(), "send_alert_emails")
    except asyncio.TimeoutError:
        await job_log.record("send_alert_emails", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("send_alert_emails", "scheduled", "error", {}, error_message=str(exc))
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
    logger.info(
        "Scheduled send_alert_emails completed: news=%d sec=%d sent=%d "
        "dedup=%d capped=%d failed=%d",
        result.news_events,
        result.sec_events,
        result.emails_sent,
        result.emails_skipped_dedup,
        result.emails_skipped_cap,
        result.emails_failed,
    )
    await job_log.record(
        "send_alert_emails", "scheduled",
        "error" if result.emails_failed else "ok",
        {
            "news_events": result.news_events,
            "sec_events": result.sec_events,
            "emails_sent": result.emails_sent,
            "dedup_skips": result.emails_skipped_dedup,
            "cap_skips": result.emails_skipped_cap,
            "failed": result.emails_failed,
        },
        duration_ms=duration_ms,
    )


async def run_scheduled_send_price_alerts() -> None:
    """Send price threshold alert emails during market hours."""
    if not _has_resend_api_key():
        logger.debug("Skipping send_price_alerts: RESEND_API_KEY is not configured.")
        return

    t0 = _time.monotonic()
    try:
        result = await _with_timeout(send_price_alerts(), "send_price_alerts")
    except asyncio.TimeoutError:
        await job_log.record("send_price_alerts", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("send_price_alerts", "scheduled", "error", {}, error_message=str(exc))
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
    logger.info(
        "Scheduled send_price_alerts completed: checked=%d triggered=%d sent=%d "
        "failed=%d cooldown=%d no_price=%d",
        result.alerts_checked,
        result.alerts_triggered,
        result.emails_sent,
        result.emails_failed,
        result.skipped_cooldown,
        result.skipped_no_price,
    )
    await job_log.record(
        "send_price_alerts", "scheduled",
        "error" if result.emails_failed else "ok",
        {
            "alerts_checked": result.alerts_checked,
            "alerts_triggered": result.alerts_triggered,
            "emails_sent": result.emails_sent,
            "failed": result.emails_failed,
            "cooldown_skips": result.skipped_cooldown,
            "no_price_skips": result.skipped_no_price,
        },
        duration_ms=duration_ms,
    )


async def run_scheduled_post_twitter_alerts() -> None:
    """Post high-impact news and SEC filing tweets via Twitter/X API v2."""
    if not _has_twitter_credentials():
        logger.debug("Skipping post_twitter_alerts: Twitter credentials not configured.")
        return

    t0 = _time.monotonic()
    try:
        result = await _with_timeout(post_twitter_alerts(), "post_twitter_alerts")
    except asyncio.TimeoutError:
        await job_log.record("post_twitter_alerts", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("post_twitter_alerts", "scheduled", "error", {}, error_message=str(exc))
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
    logger.info(
        "Scheduled post_twitter_alerts completed: news=%d sec=%d sent=%d "
        "dedup=%d cap=%d failed=%d",
        result.news_events,
        result.sec_events,
        result.tweets_sent,
        result.tweets_skipped_dedup,
        result.tweets_skipped_cap,
        result.tweets_failed,
    )
    await job_log.record(
        "post_twitter_alerts", "scheduled",
        "error" if result.tweets_failed else "ok",
        {
            "news_events": result.news_events,
            "sec_events": result.sec_events,
            "tweets_sent": result.tweets_sent,
            "dedup_skips": result.tweets_skipped_dedup,
            "cap_skips": result.tweets_skipped_cap,
            "failed": result.tweets_failed,
        },
        duration_ms=duration_ms,
        error_message=result.errors[0] if result.errors else None,
    )


async def run_scheduled_post_discord_alerts() -> None:
    """Post high-impact news and SEC filing alerts to Discord via webhook."""
    if not _has_discord_alerts_webhook():
        logger.debug("Skipping post_discord_alerts: DISCORD_WEBHOOK_ALERTS not configured.")
        return

    t0 = _time.monotonic()
    try:
        result = await _with_timeout(post_discord_alerts(), "post_discord_alerts")
    except asyncio.TimeoutError:
        await job_log.record("post_discord_alerts", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("post_discord_alerts", "scheduled", "error", {}, error_message=str(exc))
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
    logger.info(
        "Scheduled post_discord_alerts completed: news=%d sec=%d sent=%d "
        "dedup=%d failed=%d",
        result.news_events,
        result.sec_events,
        result.alerts_sent,
        result.alerts_skipped_dedup,
        result.alerts_failed,
    )
    await job_log.record(
        "post_discord_alerts", "scheduled",
        "error" if result.alerts_failed else "ok",
        {
            "news_events": result.news_events,
            "sec_events": result.sec_events,
            "alerts_sent": result.alerts_sent,
            "dedup_skips": result.alerts_skipped_dedup,
            "failed": result.alerts_failed,
        },
        duration_ms=duration_ms,
        error_message=result.errors[0] if result.errors else None,
    )


async def run_scheduled_news_scout() -> None:
    if not _has_fmp_api_key():
        logger.warning("Skipping scheduled news scout: FMP_API_KEY is not configured.")
        await job_log.record("news_scout", "scheduled", "skipped", {"reason": "no FMP_API_KEY"})
        return

    t0 = _time.monotonic()
    try:
        result = await _with_timeout(
            with_retries(
                scout_news_publishers,
                max_retries=2,
                backoff_delays=[10.0, 30.0],
                retryable_exceptions=(TransientAPIError,),
                on_retry=lambda attempt, exc: logger.warning(
                    "News scout retry %d/2 after transient error: %s",
                    attempt,
                    exc,
                ),
            ),
            "news_scout",
        )
    except asyncio.TimeoutError:
        await job_log.record("news_scout", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("news_scout", "scheduled", "error", {}, error_message=str(exc))
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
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
    await job_log.record(
        "news_scout", "scheduled",
        "error" if result.errors else "ok",
        {
            "fetched": result.articles_fetched,
            "sites_seen": result.sites_seen,
            "classified": result.sites_classified,
            "unclassified": result.sites_unclassified,
            "upserted": result.upserted,
            "errors": len(result.errors),
        },
        duration_ms=duration_ms,
        error_message=result.errors[0] if result.errors else None,
    )


async def run_scheduled_scrape_ipo_listings() -> None:
    """Scrape QOL IPO list and ingest new preferred/income securities."""
    if not _has_qol_credentials():
        logger.info(
            "Skipping scheduled IPO scrape: QOL_USERNAME/QOL_PASSWORD not configured."
        )
        await job_log.record(
            "ipo_scrape", "scheduled", "skipped", {"reason": "no QOL credentials"}
        )
        return

    t0 = _time.monotonic()
    try:
        result = await _with_timeout(scrape_ipo_listings(), "ipo_scrape")
    except asyncio.TimeoutError:
        await job_log.record(
            "ipo_scrape", "scheduled", "error", {}, error_message="Job timed out"
        )
        return
    except Exception as exc:
        await job_log.record(
            "ipo_scrape", "scheduled", "error", {}, error_message=str(exc)
        )
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
    logger.info(
        "Scheduled IPO scrape completed: found=%d new=%d inserted=%d skipped=%d errors=%d",
        result.tickers_found,
        result.new_tickers,
        result.inserted,
        result.skipped,
        len(result.errors),
    )
    if result.errors:
        logger.warning(
            "Scheduled IPO scrape had %d errors (sample=%s)",
            len(result.errors),
            result.errors[:3],
        )
    await job_log.record(
        "ipo_scrape",
        "scheduled",
        "error" if result.errors else "ok",
        {
            "tickers_found": result.tickers_found,
            "new_tickers": result.new_tickers,
            "inserted": result.inserted,
            "skipped": result.skipped,
            "errors": len(result.errors),
            "new_symbols": result.new_symbols,
        },
        duration_ms=duration_ms,
        error_message=result.errors[0] if result.errors else None,
    )


async def _run_job_log_purge() -> None:
    """
    Daily purge: remove job log entries older than 30 days.

    Intentionally no retry: this is a local DB cleanup operation.
    """
    from services.job_log import job_log as _job_log
    try:
        deleted = await _with_timeout(_job_log.purge_old(days=30), "job_log_purge")
    except asyncio.TimeoutError:
        await job_log.record("job_log_purge", "scheduled", "error", {}, error_message="Job timed out")
        return
    logger.info("Daily job log purge completed: %d rows deleted.", deleted)


async def run_scheduled_freshness_monitor() -> None:
    t0 = _time.monotonic()
    try:
        report = await _with_timeout(run_freshness_monitor(), "freshness_monitor")
    except asyncio.TimeoutError:
        await job_log.record("freshness_monitor", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("freshness_monitor", "scheduled", "error", {}, error_message=str(exc))
        raise

    duration_ms = int((_time.monotonic() - t0) * 1000)
    stale_sources = [check.source for check in report.checks if not check.is_fresh]
    await job_log.record(
        "freshness_monitor",
        "scheduled",
        "warning" if stale_sources else "ok",
        {"stale_sources": stale_sources, "total_checks": len(report.checks)},
        duration_ms=duration_ms,
    )


async def run_scheduled_stocksorters() -> None:
    """Daily lifecycle sorter run (Phase 1: new_ipo only, no FMP required)."""
    t0 = _time.monotonic()
    try:
        result = await _with_timeout(run_stocksorters(), "run_stocksorters")
    except asyncio.TimeoutError:
        await job_log.record("run_stocksorters", "scheduled", "error", {}, error_message="Job timed out")
        return
    except Exception as exc:
        await job_log.record("run_stocksorters", "scheduled", "error", {}, error_message=str(exc))
        raise

    duration_ms = int((_time.monotonic() - t0) * 1000)
    await job_log.record(
        "run_stocksorters",
        "scheduled",
        "error" if result.errors else "ok",
        {
            "total_matches": result.total_matches,
            "match_counts": result.match_counts,
            "errors": len(result.errors),
        },
        duration_ms=duration_ms,
        error_message=result.errors[0] if result.errors else None,
    )


async def run_scheduled_generate_pre_market_report() -> None:
    """Assemble and persist the daily pre-market report (Mon-Fri 7:35 AM ET)."""
    t0 = _time.monotonic()
    try:
        result = await _with_timeout(generate_pre_market_report(), "generate_pre_market_report")
    except asyncio.TimeoutError:
        await job_log.record(
            "generate_pre_market_report", "scheduled", "error", {}, error_message="Job timed out"
        )
        return
    except Exception as exc:
        await job_log.record(
            "generate_pre_market_report", "scheduled", "error", {}, error_message=str(exc)
        )
        raise
    duration_ms = int((_time.monotonic() - t0) * 1000)
    logger.info(
        "Scheduled generate_pre_market_report completed: date=%s upserted=%s "
        "ex_div_today=%d ex_div_tmrw=%d earn_today=%d earn_tmrw=%d uv=%d "
        "news=%d sec=%d eco=%d discord=%s tweet=%s errors=%d",
        result.report_date,
        result.upserted,
        result.ex_div_today_count,
        result.ex_div_tomorrow_count,
        result.earnings_today_count,
        result.earnings_tomorrow_count,
        result.unusual_volume_count,
        result.news_high_count,
        result.sec_high_count,
        result.economic_events_count,
        result.discord_posted,
        result.tweet_posted,
        len(result.errors),
    )
    if result.errors:
        logger.warning(
            "generate_pre_market_report had %d non-fatal errors: %s",
            len(result.errors),
            result.errors[:5],
        )
    await job_log.record(
        "generate_pre_market_report",
        "scheduled",
        "error" if not result.upserted else "ok",
        {
            "report_date": result.report_date,
            "ex_div_today": result.ex_div_today_count,
            "ex_div_tomorrow": result.ex_div_tomorrow_count,
            "earnings_today": result.earnings_today_count,
            "earnings_tomorrow": result.earnings_tomorrow_count,
            "unusual_volume": result.unusual_volume_count,
            "news_high": result.news_high_count,
            "sec_high": result.sec_high_count,
            "economic_events": result.economic_events_count,
            "discord_posted": result.discord_posted,
            "tweet_posted": result.tweet_posted,
            "errors": len(result.errors),
        },
        duration_ms=duration_ms,
        error_message=result.errors[0] if result.errors and not result.upserted else None,
    )


async def load_scheduler_overrides() -> None:
    """
    Read SchedulerOverride rows from DB and apply pause/resume + cron changes
    to the running scheduler. Called after start_scheduler() on app startup.
    """
    if _scheduler is None:
        return
    from database import job_session_maker
    from models.scheduler_override import SchedulerOverride
    from sqlalchemy import select

    try:
        async with job_session_maker() as session:
            result = await session.execute(select(SchedulerOverride))
            overrides = result.scalars().all()
        for ov in overrides:
            job = _scheduler.get_job(ov.job_id)
            if job is None:
                continue
            if ov.cron_expression:
                try:
                    parts = ov.cron_expression.split()
                    if len(parts) == 5:
                        minute, hour, day, month, day_of_week = parts
                        _scheduler.reschedule_job(
                            ov.job_id,
                            trigger=CronTrigger(
                                minute=minute, hour=hour, day=day,
                                month=month, day_of_week=day_of_week,
                                timezone=EASTERN_TZ,
                            ),
                        )
                except Exception:
                    logger.exception("Failed to apply cron override for %s", ov.job_id)
            if ov.is_paused:
                _scheduler.pause_job(ov.job_id)
        if overrides:
            logger.info(
                "Applied %d scheduler override(s) from DB.", len(overrides)
            )
    except Exception:
        logger.exception("Failed to load scheduler overrides from DB.")


def get_scheduler() -> AsyncIOScheduler | None:
    """Return the running scheduler instance (for admin endpoints)."""
    return _scheduler


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        return

    _scheduler = AsyncIOScheduler(timezone=EASTERN_TZ)
    has_fmp_key = _has_fmp_api_key()
    has_qol = _has_qol_credentials()

    # ETF holdings daily: Mon-Fri at 9:00 AM ET. Use admin panel for manual runs.
    _scheduler.add_job(
        run_scheduled_etf_holdings_fetch,
        trigger=CronTrigger(day_of_week="mon-fri", hour=9, minute=0, timezone=EASTERN_TZ),
        id="fetch_etf_holdings_daily",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=600,
    )
    # Pre-market report: Mon-Fri at 7:35 AM ET (after dividends/earnings fetch at 7:00/7:30).
    _scheduler.add_job(
        run_scheduled_generate_pre_market_report,
        trigger=CronTrigger(day_of_week="mon-fri", hour=7, minute=35, timezone=EASTERN_TZ),
        id="generate_pre_market_report",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=600,
    )
    # PFF duplicate repair: Mon-Fri 10:15 AM ET (after daily ETF holdings fetch).
    _scheduler.add_job(
        run_scheduled_dedupe_pff_etf_holdings,
        trigger=CronTrigger(day_of_week="mon-fri", hour=10, minute=15, timezone=EASTERN_TZ),
        id="dedupe_pff_etf_holdings_weekdays",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=300,
    )

    # QOL IPO scraper: Mon-Fri at 8:00 AM ET. Only runs if QOL credentials configured.
    if _has_qol_credentials():
        _scheduler.add_job(
            run_scheduled_scrape_ipo_listings,
            trigger=CronTrigger(day_of_week="mon-fri", hour=8, minute=0, timezone=EASTERN_TZ),
            id="scrape_ipo_listings_daily",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=600,
        )

    # Stocksorters — daily lifecycle run: 8:15 AM ET Mon-Fri.
    # Runs after QOL scraper so ipo_date data is fresh. Runs all sorters
    # (including behavioral/event-driven) to capture pre-market state.
    _scheduler.add_job(
        run_scheduled_stocksorters,
        trigger=CronTrigger(day_of_week="mon-fri", hour=8, minute=15, timezone=EASTERN_TZ),
        id="run_stocksorters_daily",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=600,
    )

    # Stocksorters — market-hours intraday run (Phase 2): every 5 min 9:32–16:02 ET.
    # Offset +2 min from price fetch so fresh prices are available before sorters run.
    # Only fires when FMP key is present (behavioral sorters need fresh price data).
    if has_fmp_key:
        _scheduler.add_job(
            run_scheduled_stocksorters,
            trigger=CronTrigger(
                day_of_week="mon-fri",
                hour="9-16",
                minute="2,7,12,17,22,27,32,37,42,47,52,57",
                timezone=EASTERN_TZ,
            ),
            id="run_stocksorters_market_hours",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=120,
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
        # News fetch: every 2 minutes, 7 days/week
        _scheduler.add_job(
            run_scheduled_news_fetch,
            trigger=CronTrigger(minute="*/2", timezone=EASTERN_TZ),
            id="fetch_news_5min",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=120,
        )
        # Publisher scout: once daily at market open (weekdays only)
        _scheduler.add_job(
            run_scheduled_news_scout,
            trigger=CronTrigger(day_of_week="mon-fri", hour=9, minute=0, timezone=EASTERN_TZ),
            id="scout_news_publishers_daily",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=300,
        )
        # SEC filing classification (FMP catch-up): every 30 min Mon-Fri 6AM-6PM ET.
        # Kept as safety net for any filings missed by the EDGAR RSS poller.
        _scheduler.add_job(
            run_scheduled_sec_filings_classify,
            trigger=CronTrigger(
                day_of_week="mon-fri", hour="6-18", minute="15,45", timezone=EASTERN_TZ
            ),
            id="classify_sec_filings_30min",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=600,
        )
        # EDGAR RSS poller: every 2 min Mon-Fri extended hours (6AM-8PM ET).
        # Primary real-time SEC signal — 3 HTTP requests per run, no FMP quota used.
        _scheduler.add_job(
            run_scheduled_edgar_rss_poll,
            trigger=CronTrigger(
                day_of_week="mon-fri", hour="6-20", minute="*/2", timezone=EASTERN_TZ
            ),
            id="poll_edgar_rss_2min",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=60,
        )
        # CIK mapping sync: daily at 6:30 AM ET (before RSS poller's first market-hours run).
        _scheduler.add_job(
            run_scheduled_sync_cik_mappings,
            trigger=CronTrigger(day_of_week="mon-fri", hour=6, minute=30, timezone=EASTERN_TZ),
            id="sync_cik_mappings_daily",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=600,
        )

    # Daily job log purge: delete entries older than 30 days. Runs at 2:00 AM ET daily.
    _scheduler.add_job(
        _run_job_log_purge,
        trigger=CronTrigger(hour=2, minute=0, timezone=EASTERN_TZ),
        id="purge_job_logs_daily",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3600,
    )

    _scheduler.add_job(
        run_scheduled_freshness_monitor,
        trigger=CronTrigger(day_of_week="mon-fri", hour="9-16", minute="*/15", timezone=EASTERN_TZ),
        id="freshness_monitor_market",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=300,
    )
    _scheduler.add_job(
        run_scheduled_freshness_monitor,
        trigger=CronTrigger(minute=0, timezone=EASTERN_TZ),
        id="freshness_monitor_hourly",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=600,
    )

    # News LLM classification: every 2 min offset by +1 min from news_fetch.
    if _has_llm_api_key():
        _scheduler.add_job(
            run_scheduled_news_classify,
            trigger=CronTrigger(minute="1-59/2", timezone=EASTERN_TZ),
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

    # Alert email delivery: every 5 min at :05 offset. Runs after classify jobs.
    if _has_resend_api_key():
        _scheduler.add_job(
            run_scheduled_send_alert_emails,
            trigger=CronTrigger(minute="5-59/5", timezone=EASTERN_TZ),
            id="send_alert_emails_5min",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=120,
        )
        # Price alerts: every 5 min at :02 during market hours Mon-Fri.
        _scheduler.add_job(
            run_scheduled_send_price_alerts,
            trigger=CronTrigger(
                day_of_week="mon-fri",
                hour="9-16",
                minute="2-59/5",
                timezone=EASTERN_TZ,
            ),
            id="send_price_alerts_5min",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=120,
        )

    # Twitter auto-posting: safety-net poller. The real-time path is the
    # in-process trigger wired into the classifier jobs; this cron run catches
    # anything the trigger missed (e.g. crash during dispatch). Cadence is
    # configurable via TWITTER_POST_CRON_MINUTE (default every 10 minutes).
    if _has_twitter_credentials():
        _scheduler.add_job(
            run_scheduled_post_twitter_alerts,
            trigger=CronTrigger(
                minute=settings.twitter_post_cron_minute, timezone=EASTERN_TZ
            ),
            id="post_twitter_alerts",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=120,
        )

    # Discord alerts auto-posting: safety-net poller mirroring the Twitter
    # cadence. The real-time path is the in-process trigger wired into the
    # classifier jobs (schedule_discord_dispatch); this cron catches anything
    # the trigger missed. Cadence is configurable via
    # DISCORD_ALERT_CRON_MINUTE (default every 5 minutes).
    if _has_discord_alerts_webhook():
        _scheduler.add_job(
            run_scheduled_post_discord_alerts,
            trigger=CronTrigger(
                minute=settings.discord_alert_cron_minute, timezone=EASTERN_TZ
            ),
            id="post_discord_alerts",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=120,
        )

    _scheduler.start()
    fmp_jobs = (
        "fetch_earnings_daily at 7:00 AM ET weekdays, "
        "fetch_prices_market_hours every 5 min at :00 (market-hours guarded), "
        "fetch_dividends_daily at 7:30 AM ET weekdays, "
        "fetch_news_5min every 2 min (7 days/week), "
        "scout_news_publishers_daily at 09:00 ET weekdays, "
        "classify_sec_filings_30min at :15/:45 Mon-Fri 6AM-6PM ET (catch-up), "
        "poll_edgar_rss_2min every 2 min Mon-Fri 6AM-8PM ET (primary), "
        "sync_cik_mappings_daily at 6:30 AM ET weekdays. "
    ) if has_fmp_key else "(FMP jobs disabled — no FMP_API_KEY) "
    llm_job = "classify_news_5min every 2 min (offset +1 min from news_fetch). " if _has_llm_api_key() else "(LLM classify disabled — no LLM_API_KEY) "
    qol_job = "scrape_ipo_listings_daily at 08:00 AM ET weekdays. " if has_qol else "(QOL IPO scraper disabled — no QOL credentials) "
    email_job = "send_alert_emails every 5 min at :05, send_price_alerts every 5 min at :02 (market hours). " if _has_resend_api_key() else "(Alert emails disabled — no RESEND_API_KEY) "
    twitter_job = (
        f"post_twitter_alerts at minute='{settings.twitter_post_cron_minute}' "
        f"(safety-net for event-driven trigger; daily cap={settings.twitter_daily_cap}, "
        f"lookback={settings.twitter_post_max_lookback_hours}h). "
    ) if _has_twitter_credentials() else "(Twitter posting disabled — no Twitter credentials) "
    discord_job = (
        f"post_discord_alerts at minute='{settings.discord_alert_cron_minute}' "
        f"(safety-net for event-driven trigger; "
        f"lookback={settings.discord_alert_max_lookback_hours}h). "
    ) if _has_discord_alerts_webhook() else "(Discord alerts disabled — no DISCORD_WEBHOOK_ALERTS) "
    logger.info(
        "APScheduler started: %s%s%s%s%s%s(fetch_etf_holdings_daily at 09:00 AM ET weekdays, "
        "generate_pre_market_report at 07:35 AM ET weekdays, "
        "dedupe_pff_etf_holdings_weekdays at 10:15 AM ET weekdays, "
        "purge_job_logs_daily at 02:00 AM, freshness_monitor_market every 15 min "
        "Mon-Fri 9AM-4PM ET, freshness_monitor_hourly at :00 hourly.)",
        fmp_jobs,
        llm_job,
        qol_job,
        email_job,
        twitter_job,
        discord_job,
    )


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is None:
        return
    _scheduler.shutdown(wait=True)
    _scheduler = None
    logger.info("APScheduler stopped (waited for running jobs).")


def force_stop_scheduler() -> None:
    """Force-stop the scheduler without waiting for running jobs."""
    global _scheduler
    if _scheduler is None:
        return
    _scheduler.shutdown(wait=False)
    _scheduler = None
    logger.warning("APScheduler force-stopped (did not wait for running jobs).")
