"""
Thin wrapper around tweepy.Client for Twitter/X API v2.

Only instantiates a client when all four credentials are present.
Import and call ``twitter_service.post_tweet()`` from job code; it will
no-op and return None when credentials are absent so the job can run
safely in unconfigured environments.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import tweepy

from config import settings

logger = logging.getLogger(__name__)

_TWEET_LIMIT = 280


def _one_cashtag(symbols: list[str]) -> str:
    """First symbol gets ``$``, the rest are plain, space-separated."""
    if not symbols:
        return ""
    first, *rest = symbols
    parts = [f"${first}", *rest]
    return " ".join(parts)


def _has_twitter_credentials() -> bool:
    return all([
        (settings.twitter_api_key or "").strip(),
        (settings.twitter_api_secret or "").strip(),
        (settings.twitter_access_token or "").strip(),
        (settings.twitter_access_token_secret or "").strip(),
    ])


class TwitterService:
    def __init__(self) -> None:
        self._client: tweepy.Client | None = None
        if _has_twitter_credentials():
            self._client = tweepy.Client(
                consumer_key=settings.twitter_api_key,
                consumer_secret=settings.twitter_api_secret,
                access_token=settings.twitter_access_token,
                access_token_secret=settings.twitter_access_token_secret,
            )

    @property
    def is_configured(self) -> bool:
        return self._client is not None

    async def post_tweet(self, text: str) -> str | None:
        """Post a tweet and return the tweet ID, or None if not configured.

        Runs the blocking tweepy call in a worker thread so async callers
        (including the event-driven dispatcher fired from classifier jobs)
        don't stall the event loop while the HTTP round-trip completes.
        """
        if self._client is None:
            logger.debug("Twitter credentials not configured; skipping tweet.")
            return None
        try:
            response = await asyncio.to_thread(self._client.create_tweet, text=text)
            tweet_id = str(response.data["id"])
            logger.info("Tweet posted successfully: id=%s", tweet_id)
            return tweet_id
        except tweepy.TweepyException as exc:
            logger.error("Failed to post tweet: %s", exc)
            raise

    async def post_morning_report_tweet(self, report_data: dict[str, Any]) -> str | None:
        """
        Compose and post a pre-market summary tweet from the daily report payload.

        Format (≤280 chars):
            Pre-Market Report 📊 YYYY-MM-DD | Ex-div: $X $Y | Earnings: $Z [BMO] | Econ: N events
        """
        if self._client is None:
            logger.debug("Twitter credentials not configured; skipping morning report tweet.")
            return None

        report_date: str = report_data.get("report_date", "")

        parts: list[str] = [f"Pre-Market Report 📊 {report_date}"]

        # Ex-div today — tickers only, up to 8 (at most one $ cashtag in this section)
        ex_div: list[dict] = report_data.get("ex_div_today", [])
        if ex_div:
            syms = _one_cashtag([item["symbol"] for item in ex_div[:8]])
            parts.append(f"Ex-div: {syms}")

        # Earnings today — tickers + optional timing badge, up to 6.
        # Whole tweet allows only one $ total: if ex-div ran above, earnings are plain;
        # if no ex-div, only the first earnings symbol gets $.
        earnings: list[dict] = report_data.get("earnings_today", [])
        if earnings:
            ticker_parts: list[str] = []
            earnings_plain = bool(ex_div)
            for i, item in enumerate(earnings[:6]):
                timing = item.get("timing") or ""
                badge = ""
                if "Pre" in timing:
                    badge = " [BMO]"
                elif "After" in timing:
                    badge = " [AMC]"
                token = f"{item['symbol']}{badge}"
                if earnings_plain:
                    ticker_parts.append(token)
                elif i == 0:
                    ticker_parts.append(f"${item['symbol']}{badge}")
                else:
                    ticker_parts.append(token)
            parts.append(f"Earnings: {' '.join(ticker_parts)}")

        # Economic events count
        eco: list[dict] = report_data.get("economic_events", [])
        if eco:
            n = len(eco)
            parts.append(f"Econ: {n} high-impact event{'s' if n != 1 else ''}")

        body = " | ".join(parts)

        # Trim body if it would overflow the tweet limit
        if len(body) > _TWEET_LIMIT:
            body = body[:_TWEET_LIMIT].rstrip(" |").rstrip()

        logger.info(
            "Posting morning report tweet (%d chars): %s", len(body), body[:80]
        )
        return await self.post_tweet(body)


twitter_service = TwitterService()
