"""
Background job + dispatcher: post high-impact news and SEC filing alerts to Twitter/X.

Hybrid design:
  * `dispatch_high_impact_event(event_type, id)` is the single post-path used by
    both the in-process trigger (classifiers → `schedule_dispatch`) and the
    safety-net poller. It owns dedupe, daily cap, X API call, and log write.
  * `post_twitter_alerts()` is the safety-net poller. It scans for high-impact
    rows not yet present in `twitter_post_log` within the max lookback window
    and calls the dispatcher per row.

The unique constraint on `twitter_post_log(event_type, event_id)` remains the
correctness backstop against duplicates, regardless of whether trigger or
poller wins the race.

No-ops on all paths when Twitter credentials are absent.
"""

from __future__ import annotations

import asyncio
import logging
import time as _time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import String, and_, cast, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import job_session_maker
from models.news_article import NewsArticle
from models.sec_filing_classification import SecFilingClassification
from models.twitter_post_log import TwitterPostLog
from services.twitter_service import twitter_service

logger = logging.getLogger(__name__)

_MAX_TWEET_LENGTH = 280


def _format_tickers_one_cashtag(primary: str | None, rest: list[str]) -> str:
    tokens: list[str] = []
    seen: set[str] = set()
    if primary:
        tokens.append(f"${primary}")
        seen.add(primary)
    for t in rest:
        if t and t not in seen:
            tokens.append(t)
            seen.add(t)
    return " ".join(tokens).strip()


@dataclass
class TwitterJobResult:
    news_events: int = 0
    sec_events: int = 0
    tweets_sent: int = 0
    tweets_skipped_dedup: int = 0
    tweets_skipped_cap: int = 0
    tweets_failed: int = 0
    errors: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Tweet formatters (one X cashtag per tweet)
# ---------------------------------------------------------------------------

def _build_news_tweet(article: NewsArticle) -> str:
    app_url = settings.app_url.rstrip("/")
    detail_url = f"{app_url}/news/{article.id}"

    preferred = list(article.affected_preferred_tickers or [])
    common = [s for s in (article.tagged_symbols or []) if s not in preferred]
    primary = common[0] if common else (preferred[0] if preferred else None)
    rest = [
        *[s for s in common if s != primary],
        *[p for p in preferred if p != primary],
    ]

    headline = (article.headline or "")[:120]

    def _compose(ticker_str: str) -> str:
        return (
            f"🔴 HIGH IMPACT: {headline}\n\n"
            f"{ticker_str}\n\n"
            f"Analysis: {detail_url}\n\n"
            "#PreferredStocks #Investing"
        )

    rest_work = list(rest)
    prim: str | None = primary

    while True:
        ticker_str = _format_tickers_one_cashtag(prim, rest_work)
        base = _compose(ticker_str)
        if len(base) <= _MAX_TWEET_LENGTH:
            return base
        if rest_work:
            rest_work.pop()
        elif prim:
            prim = None
        else:
            break

    ticker_str = _format_tickers_one_cashtag(prim, rest_work)
    return _compose(ticker_str)[:_MAX_TWEET_LENGTH]


def _build_sec_tweet(filing: SecFilingClassification) -> str:
    app_url = settings.app_url.rstrip("/")
    detail_url = f"{app_url}/sec/{filing.id}"

    primary = filing.symbol or None
    preferred = list(filing.affected_preferred_tickers or [])
    rest = [p for p in preferred if p != primary]

    form_type = filing.form_type or "Filing"
    category = filing.impact_category or ""

    def _compose(ticker_str: str) -> str:
        return (
            f"🔴 SEC {form_type} HIGH IMPACT: {filing.symbol} — {category}\n\n"
            f"{ticker_str}\n\n"
            f"Analysis: {detail_url}\n\n"
            "#PreferredStocks #SEC"
        )

    rest_work = list(rest)
    prim: str | None = primary

    while True:
        ticker_str = _format_tickers_one_cashtag(prim, rest_work)
        base = _compose(ticker_str)
        if len(base) <= _MAX_TWEET_LENGTH:
            return base
        if rest_work:
            rest_work.pop()
        elif prim:
            prim = None
        else:
            break

    ticker_str = _format_tickers_one_cashtag(prim, rest_work)
    return _compose(ticker_str)[:_MAX_TWEET_LENGTH]


# ---------------------------------------------------------------------------
# Internal DB helpers
# ---------------------------------------------------------------------------

async def _count_sent_last_24h(session: AsyncSession) -> int:
    """Return number of `sent` tweets logged in the last 24 hours."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    result = await session.execute(
        select(func.count(TwitterPostLog.id)).where(
            and_(
                TwitterPostLog.status == "sent",
                TwitterPostLog.created_at >= cutoff,
            )
        )
    )
    return int(result.scalar() or 0)


async def _event_already_logged(
    session: AsyncSession, event_type: str, event_id: str
) -> bool:
    result = await session.execute(
        select(func.count(TwitterPostLog.id)).where(
            and_(
                TwitterPostLog.event_type == event_type,
                TwitterPostLog.event_id == event_id,
            )
        )
    )
    return (result.scalar() or 0) > 0


# ---------------------------------------------------------------------------
# Dispatcher — single post-path for trigger + poller
# ---------------------------------------------------------------------------

async def dispatch_high_impact_event(event_type: str, event_id: int) -> str:
    """Post one high-impact event to X.

    Safe to call from any context. Never raises — intended for fire-and-forget.

    Returns one of:
      * ``"sent"``      — tweet posted successfully, log row inserted
      * ``"dedup"``     — event already in `twitter_post_log` (including race)
      * ``"cap"``       — daily cap reached, nothing sent
      * ``"failed"``    — X API rejected; failed log row inserted
      * ``"not_high"``  — row exists but is not `impact_level="high"`
      * ``"missing"``   — row does not exist (stale id)
      * ``"not_configured"`` — Twitter credentials absent
      * ``"invalid"``   — caller provided an unknown event_type
    """
    if event_type not in ("news", "sec"):
        logger.warning(
            "dispatch_high_impact_event: invalid event_type=%r id=%s",
            event_type, event_id,
        )
        return "invalid"

    t0 = _time.monotonic()

    if not twitter_service.is_configured:
        logger.debug(
            "dispatch_high_impact_event: credentials absent, skipping %s_%d",
            event_type, event_id,
        )
        return "not_configured"

    log_event_id = f"{event_type}_{event_id}"

    try:
        async with job_session_maker() as session:
            # Load event row and verify high-impact.
            if event_type == "news":
                row = await session.get(NewsArticle, event_id)
            else:
                row = await session.get(SecFilingClassification, event_id)

            if row is None:
                logger.info(
                    "dispatch event=%s result=missing latency_ms=%d",
                    log_event_id,
                    int((_time.monotonic() - t0) * 1000),
                )
                return "missing"

            if (row.impact_level or "").lower() != "high":
                logger.debug(
                    "dispatch event=%s result=not_high level=%s",
                    log_event_id, row.impact_level,
                )
                return "not_high"

            # Dedupe: already posted (or logged as failed) for this event.
            if await _event_already_logged(session, event_type, log_event_id):
                logger.info(
                    "dispatch event=%s result=dedup latency_ms=%d",
                    log_event_id,
                    int((_time.monotonic() - t0) * 1000),
                )
                return "dedup"

            # Daily cap: do not even attempt the X call once we're at the cap.
            sent_last_24h = await _count_sent_last_24h(session)
            if sent_last_24h >= settings.twitter_daily_cap:
                logger.warning(
                    "dispatch event=%s result=cap sent_24h=%d cap=%d",
                    log_event_id, sent_last_24h, settings.twitter_daily_cap,
                )
                return "cap"

            # Build tweet text.
            if event_type == "news":
                tweet_text = _build_news_tweet(row)
            else:
                tweet_text = _build_sec_tweet(row)

            # Call the X API. On failure, we still insert a failed log row
            # so the poller won't retry a permanent-failure event.
            tweet_id: str | None = None
            send_error: str | None = None
            try:
                tweet_id = await twitter_service.post_tweet(tweet_text)
                status = "sent"
            except Exception as exc:
                send_error = str(exc)
                status = "failed"
                logger.exception(
                    "dispatch event=%s twitter_error=%s",
                    log_event_id, send_error,
                )

            session.add(TwitterPostLog(
                event_type=event_type,
                event_id=log_event_id,
                tweet_id=tweet_id,
                tweet_text=tweet_text,
                status=status,
                error_message=send_error,
            ))

            # Race window: another caller may have inserted the same
            # (event_type, event_id) between our dedupe check and this
            # commit. The uq_twitter_post_log_event unique constraint
            # turns that into an IntegrityError — treat it as dedup.
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                logger.info(
                    "dispatch event=%s result=dedup-on-commit (race) latency_ms=%d",
                    log_event_id,
                    int((_time.monotonic() - t0) * 1000),
                )
                return "dedup"

            latency_ms = int((_time.monotonic() - t0) * 1000)
            if status == "sent":
                logger.info(
                    "dispatch event=%s result=sent tweet_id=%s latency_ms=%d",
                    log_event_id, tweet_id, latency_ms,
                )
                return "sent"
            logger.info(
                "dispatch event=%s result=failed latency_ms=%d error=%s",
                log_event_id, latency_ms, send_error,
            )
            return "failed"

    except Exception:
        # Absolute never-raise contract for fire-and-forget callers.
        logger.exception(
            "dispatch event=%s_%d: unhandled exception",
            event_type, event_id,
        )
        return "failed"


def schedule_dispatch(event_type: str, event_id: int) -> None:
    """Fire-and-forget scheduler for a dispatch call from any caller.

    Creates a task on the currently running event loop so classifier jobs
    don't block on the Twitter round-trip. If there's no running loop
    (e.g. sync test contexts), this is a no-op.
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        logger.debug(
            "schedule_dispatch: no running loop; skipping immediate dispatch for %s_%d",
            event_type, event_id,
        )
        return
    loop.create_task(dispatch_high_impact_event(event_type, event_id))


# ---------------------------------------------------------------------------
# Safety-net poller
# ---------------------------------------------------------------------------

async def _load_unposted_news_ids(
    session: AsyncSession, since: datetime
) -> list[int]:
    """IDs of high-impact news articles missing from twitter_post_log."""
    stmt = (
        select(NewsArticle.id)
        .where(
            NewsArticle.classified_at >= since,
            NewsArticle.impact_level == "high",
            ~exists().where(
                and_(
                    TwitterPostLog.event_type == "news",
                    TwitterPostLog.event_id
                    == func.concat("news_", cast(NewsArticle.id, String)),
                )
            ),
        )
        .order_by(NewsArticle.classified_at.asc())  # oldest first, fair catch-up
    )
    result = await session.execute(stmt)
    return [row[0] for row in result.all()]


async def _load_unposted_sec_ids(
    session: AsyncSession, since: datetime
) -> list[int]:
    """IDs of high-impact SEC filings missing from twitter_post_log."""
    stmt = (
        select(SecFilingClassification.id)
        .where(
            SecFilingClassification.classified_at >= since,
            SecFilingClassification.impact_level == "high",
            ~exists().where(
                and_(
                    TwitterPostLog.event_type == "sec",
                    TwitterPostLog.event_id
                    == func.concat("sec_", cast(SecFilingClassification.id, String)),
                )
            ),
        )
        .order_by(SecFilingClassification.classified_at.asc())
    )
    result = await session.execute(stmt)
    return [row[0] for row in result.all()]


async def post_twitter_alerts() -> TwitterJobResult:
    """Safety-net poller.

    Walks every high-impact news / SEC row inside the configured max lookback
    window that is not yet represented in `twitter_post_log`, and routes each
    through the dispatcher. The dispatcher enforces the daily cap and the
    unique constraint handles races with the event-driven trigger.
    """
    stats = TwitterJobResult()
    since = datetime.now(timezone.utc) - timedelta(
        hours=settings.twitter_post_max_lookback_hours
    )

    if not twitter_service.is_configured:
        # Count what we would have posted, for observability.
        async with job_session_maker() as session:
            news_ids = await _load_unposted_news_ids(session, since)
            sec_ids = await _load_unposted_sec_ids(session, since)
        stats.news_events = len(news_ids)
        stats.sec_events = len(sec_ids)
        logger.debug(
            "Skipping post_twitter_alerts: Twitter credentials not configured "
            "(found %d news + %d sec events that would otherwise post).",
            stats.news_events,
            stats.sec_events,
        )
        return stats

    async with job_session_maker() as session:
        news_ids = await _load_unposted_news_ids(session, since)
        sec_ids = await _load_unposted_sec_ids(session, since)

    stats.news_events = len(news_ids)
    stats.sec_events = len(sec_ids)

    if not news_ids and not sec_ids:
        return stats

    for aid in news_ids:
        outcome = await dispatch_high_impact_event("news", aid)
        _tally(stats, outcome)

    for fid in sec_ids:
        outcome = await dispatch_high_impact_event("sec", fid)
        _tally(stats, outcome)

    return stats


def _tally(stats: TwitterJobResult, outcome: str) -> None:
    if outcome == "sent":
        stats.tweets_sent += 1
    elif outcome == "dedup":
        stats.tweets_skipped_dedup += 1
    elif outcome == "cap":
        stats.tweets_skipped_cap += 1
    elif outcome == "failed":
        stats.tweets_failed += 1
        stats.errors.append("twitter_post_failed")
