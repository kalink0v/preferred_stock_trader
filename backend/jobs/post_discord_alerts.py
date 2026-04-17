"""
Background job + dispatcher: post high-impact news and SEC filing alerts to
Discord via the alerts webhook.

Mirrors the hybrid design of ``post_twitter_alerts``:

  * ``dispatch_high_impact_discord_event(event_type, id)`` is the single
    post-path used by both the in-process trigger (classifiers →
    ``schedule_discord_dispatch``) and the safety-net poller. It owns dedupe,
    the Discord webhook call, and the log write.
  * ``post_discord_alerts()`` is the safety-net poller. It scans for
    high-impact rows not yet present in ``discord_post_log`` within the max
    lookback window and calls the dispatcher per row.

The unique constraint on ``discord_post_log(event_type, event_id)`` remains
the correctness backstop against duplicates, regardless of whether trigger
or poller wins the race.

No-ops on all paths when ``DISCORD_WEBHOOK_ALERTS`` is absent.
"""

from __future__ import annotations

import asyncio
import logging
import time as _time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import String, and_, cast, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import job_session_maker
from models.discord_post_log import DiscordPostLog
from models.news_article import NewsArticle
from models.sec_filing_classification import SecFilingClassification
from services.discord_service import discord_service

logger = logging.getLogger(__name__)


@dataclass
class DiscordAlertsJobResult:
    news_events: int = 0
    sec_events: int = 0
    alerts_sent: int = 0
    alerts_skipped_dedup: int = 0
    alerts_failed: int = 0
    errors: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Payload builders — shape rows into the dict that discord_service expects
# ---------------------------------------------------------------------------

def _news_row_to_payload(article: NewsArticle) -> dict[str, Any]:
    base = settings.app_url.rstrip("/")
    return {
        "id": article.id,
        "headline": article.headline or "",
        "affected_tickers": article.affected_preferred_tickers or article.tagged_symbols or [],
        "affected_preferred_tickers": article.affected_preferred_tickers or [],
        "impact_category": article.impact_category,
        "category": article.impact_category,
        "detail_url": f"{base}/news/{article.id}",
        "source_url": article.source_url,
    }


def _sec_row_to_payload(filing: SecFilingClassification) -> dict[str, Any]:
    base = settings.app_url.rstrip("/")
    return {
        "id": filing.id,
        "headline": filing.impact_reason or f"{filing.symbol} — {filing.form_type or 'Filing'}",
        "symbol": filing.symbol,
        "form_type": filing.form_type,
        "affected_tickers": filing.affected_preferred_tickers or [],
        "affected_preferred_tickers": filing.affected_preferred_tickers or [],
        "impact_category": filing.impact_category,
        "category": filing.impact_category,
        "detail_url": f"{base}/sec/{filing.id}",
        "filing_url": filing.filing_url,
    }


# ---------------------------------------------------------------------------
# Internal DB helpers
# ---------------------------------------------------------------------------

async def _event_already_logged(
    session: AsyncSession, event_type: str, event_id: str
) -> bool:
    result = await session.execute(
        select(func.count(DiscordPostLog.id)).where(
            and_(
                DiscordPostLog.event_type == event_type,
                DiscordPostLog.event_id == event_id,
            )
        )
    )
    return (result.scalar() or 0) > 0


# ---------------------------------------------------------------------------
# Dispatcher — single post-path for trigger + poller
# ---------------------------------------------------------------------------

async def dispatch_high_impact_discord_event(event_type: str, event_id: int) -> str:
    """Post one high-impact event to the Discord alerts webhook.

    Safe to call from any context. Never raises — intended for fire-and-forget.

    Returns one of:
      * ``"sent"``            — embed posted successfully, log row inserted
      * ``"dedup"``           — event already in ``discord_post_log`` (including race)
      * ``"failed"``          — Discord webhook rejected; failed log row inserted
      * ``"not_high"``        — row exists but is not ``impact_level="high"``
      * ``"missing"``         — row does not exist (stale id)
      * ``"not_configured"``  — ``DISCORD_WEBHOOK_ALERTS`` is absent
      * ``"invalid"``         — caller provided an unknown event_type
    """
    if event_type not in ("news", "sec"):
        logger.warning(
            "dispatch_high_impact_discord_event: invalid event_type=%r id=%s",
            event_type, event_id,
        )
        return "invalid"

    t0 = _time.monotonic()

    if not discord_service.alerts_configured:
        logger.debug(
            "dispatch_high_impact_discord_event: DISCORD_WEBHOOK_ALERTS absent, "
            "skipping %s_%d",
            event_type, event_id,
        )
        return "not_configured"

    log_event_id = f"{event_type}_{event_id}"

    try:
        async with job_session_maker() as session:
            if event_type == "news":
                row = await session.get(NewsArticle, event_id)
            else:
                row = await session.get(SecFilingClassification, event_id)

            if row is None:
                logger.info(
                    "discord dispatch event=%s result=missing latency_ms=%d",
                    log_event_id,
                    int((_time.monotonic() - t0) * 1000),
                )
                return "missing"

            if (row.impact_level or "").lower() != "high":
                logger.debug(
                    "discord dispatch event=%s result=not_high level=%s",
                    log_event_id, row.impact_level,
                )
                return "not_high"

            if await _event_already_logged(session, event_type, log_event_id):
                logger.info(
                    "discord dispatch event=%s result=dedup latency_ms=%d",
                    log_event_id,
                    int((_time.monotonic() - t0) * 1000),
                )
                return "dedup"

            if event_type == "news":
                payload = _news_row_to_payload(row)
            else:
                payload = _sec_row_to_payload(row)

            # Call the Discord webhook. On failure, insert a failed log row
            # so the poller won't retry a permanent-failure event.
            send_error: str | None = None
            try:
                ok = await discord_service.post_alert_embed(event_type, payload)
                status = "sent" if ok else "failed"
                if not ok:
                    send_error = "discord_service.post_alert_embed returned False"
            except Exception as exc:
                send_error = str(exc)
                status = "failed"
                logger.exception(
                    "discord dispatch event=%s discord_error=%s",
                    log_event_id, send_error,
                )

            session.add(DiscordPostLog(
                event_type=event_type,
                event_id=log_event_id,
                status=status,
                error_message=send_error,
            ))

            # Race window: another caller may have inserted the same
            # (event_type, event_id) between our dedupe check and this
            # commit. The uq_discord_post_log_event unique constraint
            # turns that into an IntegrityError — treat it as dedup.
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                logger.info(
                    "discord dispatch event=%s result=dedup-on-commit (race) latency_ms=%d",
                    log_event_id,
                    int((_time.monotonic() - t0) * 1000),
                )
                return "dedup"

            latency_ms = int((_time.monotonic() - t0) * 1000)
            if status == "sent":
                logger.info(
                    "discord dispatch event=%s result=sent latency_ms=%d",
                    log_event_id, latency_ms,
                )
                return "sent"
            logger.info(
                "discord dispatch event=%s result=failed latency_ms=%d error=%s",
                log_event_id, latency_ms, send_error,
            )
            return "failed"

    except Exception:
        logger.exception(
            "discord dispatch event=%s_%d: unhandled exception",
            event_type, event_id,
        )
        return "failed"


def schedule_discord_dispatch(event_type: str, event_id: int) -> None:
    """Fire-and-forget scheduler for a Discord dispatch from any caller.

    Creates a task on the currently running event loop so classifier jobs
    don't block on the Discord round-trip. If there's no running loop
    (e.g. sync test contexts), this is a no-op.
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        logger.debug(
            "schedule_discord_dispatch: no running loop; skipping immediate "
            "dispatch for %s_%d",
            event_type, event_id,
        )
        return
    loop.create_task(dispatch_high_impact_discord_event(event_type, event_id))


# ---------------------------------------------------------------------------
# Safety-net poller
# ---------------------------------------------------------------------------

async def _load_unposted_news_ids(
    session: AsyncSession, since: datetime
) -> list[int]:
    """IDs of high-impact news articles missing from discord_post_log."""
    stmt = (
        select(NewsArticle.id)
        .where(
            NewsArticle.classified_at >= since,
            NewsArticle.impact_level == "high",
            ~exists().where(
                and_(
                    DiscordPostLog.event_type == "news",
                    DiscordPostLog.event_id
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
    """IDs of high-impact SEC filings missing from discord_post_log."""
    stmt = (
        select(SecFilingClassification.id)
        .where(
            SecFilingClassification.classified_at >= since,
            SecFilingClassification.impact_level == "high",
            ~exists().where(
                and_(
                    DiscordPostLog.event_type == "sec",
                    DiscordPostLog.event_id
                    == func.concat("sec_", cast(SecFilingClassification.id, String)),
                )
            ),
        )
        .order_by(SecFilingClassification.classified_at.asc())
    )
    result = await session.execute(stmt)
    return [row[0] for row in result.all()]


async def post_discord_alerts() -> DiscordAlertsJobResult:
    """Safety-net poller.

    Walks every high-impact news / SEC row inside the configured max lookback
    window that is not yet represented in ``discord_post_log``, and routes
    each through the dispatcher. The dispatcher enforces dedupe and the
    unique constraint handles races with the event-driven trigger.
    """
    stats = DiscordAlertsJobResult()
    since = datetime.now(timezone.utc) - timedelta(
        hours=settings.discord_alert_max_lookback_hours
    )

    if not discord_service.alerts_configured:
        async with job_session_maker() as session:
            news_ids = await _load_unposted_news_ids(session, since)
            sec_ids = await _load_unposted_sec_ids(session, since)
        stats.news_events = len(news_ids)
        stats.sec_events = len(sec_ids)
        logger.debug(
            "Skipping post_discord_alerts: DISCORD_WEBHOOK_ALERTS not configured "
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
        outcome = await dispatch_high_impact_discord_event("news", aid)
        _tally(stats, outcome)

    for fid in sec_ids:
        outcome = await dispatch_high_impact_discord_event("sec", fid)
        _tally(stats, outcome)

    return stats


def _tally(stats: DiscordAlertsJobResult, outcome: str) -> None:
    if outcome == "sent":
        stats.alerts_sent += 1
    elif outcome == "dedup":
        stats.alerts_skipped_dedup += 1
    elif outcome == "failed":
        stats.alerts_failed += 1
        stats.errors.append("discord_post_failed")
