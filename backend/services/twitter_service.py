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

import tweepy

from config import settings

logger = logging.getLogger(__name__)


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


twitter_service = TwitterService()
