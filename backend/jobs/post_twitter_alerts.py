"""
Background job: post high-impact news and SEC filing alerts to Twitter/X.

Runs every hour at :07. For each recently-classified event with
impact_level="high", deduplicates against twitter_post_log, formats a
≤280-character tweet, and posts via the Twitter API v2.

Only executes when all four Twitter credentials are configured.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import job_session_maker
from models.news_article import NewsArticle
from models.sec_filing_classification import SecFilingClassification
from models.twitter_post_log import TwitterPostLog
from services.twitter_service import twitter_service

logger = logging.getLogger(__name__)

LOOKBACK_MINUTES = 10
_MAX_TWEET_LENGTH = 280


@dataclass
class TwitterJobResult:
    news_events: int = 0
    sec_events: int = 0
    tweets_sent: int = 0
    tweets_skipped_dedup: int = 0
    tweets_failed: int = 0
    errors: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------

async def _get_recent_news(session: AsyncSession, since: datetime) -> list[NewsArticle]:
    result = await session.execute(
        select(NewsArticle)
        .where(
            and_(
                NewsArticle.classified_at >= since,
                NewsArticle.impact_level == "high",
            )
        )
        .order_by(NewsArticle.classified_at.asc())
    )
    return list(result.scalars().all())


async def _get_recent_sec(
    session: AsyncSession, since: datetime
) -> list[SecFilingClassification]:
    result = await session.execute(
        select(SecFilingClassification)
        .where(
            and_(
                SecFilingClassification.classified_at >= since,
                SecFilingClassification.impact_level == "high",
            )
        )
        .order_by(SecFilingClassification.classified_at.asc())
    )
    return list(result.scalars().all())


async def _already_posted(session: AsyncSession, event_type: str, event_id: str) -> bool:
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
# Tweet formatters
# ---------------------------------------------------------------------------

def _build_news_tweet(article: NewsArticle) -> str:
    app_url = settings.app_url.rstrip("/")
    detail_url = f"{app_url}/news/{article.id}"

    preferred = article.affected_preferred_tickers or []
    common_candidates = [
        s for s in (article.tagged_symbols or [])
        if s not in preferred
    ]

    preferred_str = " ".join(f"${t}" for t in preferred)
    common_str = " ".join(f"${t}" for t in common_candidates)
    ticker_str = f"{common_str} {preferred_str}".strip()

    headline = (article.headline or "")[:120]

    base = (
        f"🔴 HIGH IMPACT: {headline}\n\n"
        f"{ticker_str}\n\n"
        f"Analysis: {detail_url}\n\n"
        "#PreferredStocks #Investing"
    )

    if len(base) <= _MAX_TWEET_LENGTH:
        return base

    # Progressively truncate tickers to fit
    while ticker_str and len(base) > _MAX_TWEET_LENGTH:
        parts = ticker_str.rsplit(" ", 1)
        ticker_str = parts[0] if len(parts) > 1 else ""
        base = (
            f"🔴 HIGH IMPACT: {headline}\n\n"
            f"{ticker_str}\n\n"
            f"Analysis: {detail_url}\n\n"
            "#PreferredStocks #Investing"
        ).strip()

    return base[:_MAX_TWEET_LENGTH]


def _build_sec_tweet(filing: SecFilingClassification) -> str:
    app_url = settings.app_url.rstrip("/")
    detail_url = f"{app_url}/sec/{filing.id}"

    preferred = filing.affected_preferred_tickers or []
    symbol_cashtag = f"${filing.symbol}" if filing.symbol else ""
    preferred_str = " ".join(f"${t}" for t in preferred)
    ticker_str = f"{symbol_cashtag} {preferred_str}".strip()

    form_type = filing.form_type or "Filing"
    category = filing.impact_category or ""

    base = (
        f"🔴 SEC {form_type} HIGH IMPACT: {filing.symbol} — {category}\n\n"
        f"{ticker_str}\n\n"
        f"Analysis: {detail_url}\n\n"
        "#PreferredStocks #SEC"
    )

    if len(base) <= _MAX_TWEET_LENGTH:
        return base

    while ticker_str and len(base) > _MAX_TWEET_LENGTH:
        parts = ticker_str.rsplit(" ", 1)
        ticker_str = parts[0] if len(parts) > 1 else ""
        base = (
            f"🔴 SEC {form_type} HIGH IMPACT: {filing.symbol} — {category}\n\n"
            f"{ticker_str}\n\n"
            f"Analysis: {detail_url}\n\n"
            "#PreferredStocks #SEC"
        ).strip()

    return base[:_MAX_TWEET_LENGTH]


# ---------------------------------------------------------------------------
# Main job entry point
# ---------------------------------------------------------------------------

async def post_twitter_alerts() -> TwitterJobResult:
    """Post high-impact news and SEC filing tweets. No-ops if credentials are absent."""
    stats = TwitterJobResult()
    since = datetime.now(timezone.utc) - timedelta(minutes=LOOKBACK_MINUTES)

    async with job_session_maker() as session:
        news_events = await _get_recent_news(session, since)
        sec_events = await _get_recent_sec(session, since)
        stats.news_events = len(news_events)
        stats.sec_events = len(sec_events)

        if not news_events and not sec_events:
            return stats

        if not twitter_service.is_configured:
            logger.debug(
                "Skipping post_twitter_alerts: Twitter credentials not configured "
                "(found %d news + %d sec events that would otherwise post).",
                stats.news_events,
                stats.sec_events,
            )
            return stats

        for article in news_events:
            event_id = f"news_{article.id}"
            if await _already_posted(session, "news", event_id):
                stats.tweets_skipped_dedup += 1
                continue

            tweet_text = _build_news_tweet(article)
            try:
                tweet_id = await twitter_service.post_tweet(tweet_text)
                session.add(TwitterPostLog(
                    event_type="news",
                    event_id=event_id,
                    tweet_id=tweet_id,
                    tweet_text=tweet_text,
                    status="sent",
                ))
                stats.tweets_sent += 1
            except Exception as exc:
                err = str(exc)
                logger.exception("Failed to tweet news event %s: %s", event_id, err)
                session.add(TwitterPostLog(
                    event_type="news",
                    event_id=event_id,
                    tweet_id=None,
                    tweet_text=tweet_text,
                    status="failed",
                    error_message=err,
                ))
                stats.tweets_failed += 1
                stats.errors.append(err)

        for filing in sec_events:
            event_id = f"sec_{filing.id}"
            if await _already_posted(session, "sec", event_id):
                stats.tweets_skipped_dedup += 1
                continue

            tweet_text = _build_sec_tweet(filing)
            try:
                tweet_id = await twitter_service.post_tweet(tweet_text)
                session.add(TwitterPostLog(
                    event_type="sec",
                    event_id=event_id,
                    tweet_id=tweet_id,
                    tweet_text=tweet_text,
                    status="sent",
                ))
                stats.tweets_sent += 1
            except Exception as exc:
                err = str(exc)
                logger.exception("Failed to tweet SEC event %s: %s", event_id, err)
                session.add(TwitterPostLog(
                    event_type="sec",
                    event_id=event_id,
                    tweet_id=None,
                    tweet_text=tweet_text,
                    status="failed",
                    error_message=err,
                ))
                stats.tweets_failed += 1
                stats.errors.append(err)

        await session.commit()

    return stats
