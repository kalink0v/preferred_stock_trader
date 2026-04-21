"""
Thin wrapper around tweepy.Client for Twitter/X API v2.

Only instantiates a client when all four credentials are present.
Import and call ``twitter_service.post_tweet()`` or
``twitter_service.post_morning_report_tweet()`` from job code; both will
no-op and return None when credentials are absent so the job can run
safely in unconfigured environments.

The morning Pre-Market Report posts a **marketing-forward thread** (2 to 6
tweets). Each content tweet deep-links into a specific section of the
webapp (dividend calendar, earnings calendar, ETF holdings, news) and the
thread closes with a soft sign-up CTA to ``{APP_URL}/pricing``. Every
individual tweet still respects the X Basic "one ``$`` cashtag per tweet"
convention.
"""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime
from typing import Any

import tweepy

from config import settings

logger = logging.getLogger(__name__)

_TWEET_LIMIT = 280
# X wraps every URL in a t.co short link that is always counted as 23 characters,
# regardless of the actual URL length. We do the same when measuring candidate
# tweets so drafts that fit locally also fit on X.
_TCO_LEN = 23
_URL_RE = re.compile(r"https?://\S+")


def _measure_tweet_len(text: str) -> int:
    """Count characters as X does: every URL counts as 23 (t.co wrapped)."""
    stripped = _URL_RE.sub("x" * _TCO_LEN, text)
    return len(stripped)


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


# ---------------------------------------------------------------------------
# Tweet builders (pure functions — unit-tested independently of tweepy)
# ---------------------------------------------------------------------------


def _app_url() -> str:
    """Return APP_URL without a trailing slash for clean link composition."""
    base = (settings.app_url or "").rstrip("/")
    return base or "http://localhost:3000"


def _weekday_label(report_date: str) -> str:
    """Format ``YYYY-MM-DD`` as ``Tue, Apr 21`` for the hook. Falls back gracefully.

    Built manually instead of with ``strftime("%-d")`` because the GNU
    hyphen-modifier is not portable to Windows, where development and
    cross-platform tests sometimes run.
    """
    try:
        d = datetime.strptime(report_date, "%Y-%m-%d")
        return f"{d.strftime('%a')}, {d.strftime('%b')} {d.day}"
    except (ValueError, TypeError):
        return report_date or ""


def _primary_and_rest(symbols: list[str]) -> tuple[str, list[str]]:
    """Split into (primary, rest) dropping falsy entries."""
    clean = [s for s in symbols if s]
    if not clean:
        return "", []
    return clean[0], clean[1:]


def _build_hook_tweet(report_date: str, counts: dict[str, int]) -> str:
    """
    Tweet 1: scroll-stopping hook. No link, no cashtag.

    ``counts`` keys we read: ``ex_div_today``, ``earnings_today``, ``economic``.
    Section lines are omitted when the count is zero. Always returns a non-None
    string; callers decide whether to actually post it based on whether any
    content tweets will follow.
    """
    label = _weekday_label(report_date)
    header = f"🌅 Pre-Market Edge — {label}" if label else "🌅 Pre-Market Edge"

    bullets: list[str] = []
    ex_div = counts.get("ex_div_today", 0)
    earn = counts.get("earnings_today", 0)
    eco = counts.get("economic", 0)
    if ex_div:
        bullets.append(f"• {ex_div} going ex-dividend")
    if earn:
        bullets.append(f"• {earn} preferred issuer{'s' if earn != 1 else ''} reporting")
    if eco:
        bullets.append(f"• {eco} high-impact macro event{'s' if eco != 1 else ''}")

    sections: list[str] = [header]
    if bullets:
        sections.append("Today for preferred-stock traders:\n" + "\n".join(bullets))
    sections.append("The full breakdown 🧵👇")
    return "\n\n".join(sections)


def _format_ticker_line(primary: str, visible_rest: list[str], dropped: int, sep: str = " · ") -> str:
    """Format ``$PRIM · REST1 · REST2 +N more`` with one cashtag on primary."""
    if not primary:
        return ""
    parts = [f"${primary}", *visible_rest]
    line = sep.join(parts)
    if dropped > 0:
        line = f"{line} +{dropped} more"
    return line


def _build_ex_div_tweet(ex_div_today: list[dict]) -> str | None:
    """Tweet 2: ex-dividends today → dividend calendar. None when empty."""
    symbols = [item["symbol"] for item in ex_div_today if item.get("symbol")]
    if not symbols:
        return None

    primary, rest = _primary_and_rest(symbols)
    link = f"{_app_url()}/calendar"

    def _assemble(ticker_line: str) -> str:
        return (
            "💸 Going ex-dividend today:\n\n"
            f"{ticker_line}\n\n"
            "Miss the ex-date = miss the payout.\n\n"
            "Every preferred dividend — ex, record, pay dates:\n"
            f"{link}"
        )

    # Start with all rest tickers visible; shrink from the tail until the
    # assembled body fits. Primary cashtag is never dropped.
    visible = list(rest)
    dropped = 0
    while True:
        ticker_line = _format_ticker_line(primary, visible, dropped)
        body = _assemble(ticker_line)
        if _measure_tweet_len(body) <= _TWEET_LIMIT:
            return body
        if not visible:
            # Couldn't fit even with just the primary cashtag; force-truncate.
            return body[:_TWEET_LIMIT]
        visible.pop()
        dropped += 1


def _format_earnings_token(item: dict) -> str:
    sym = item.get("symbol") or ""
    timing = item.get("timing") or ""
    if "Pre" in timing:
        return f"{sym} [BMO]"
    if "After" in timing:
        return f"{sym} [AMC]"
    return sym


def _build_earnings_tweet(earnings_today: list[dict]) -> str | None:
    """Tweet 3: earnings today → earnings tab on /calendar. None when empty."""
    tokens = [_format_earnings_token(e) for e in earnings_today if e.get("symbol")]
    if not tokens:
        return None

    # The first token already has its timing badge; we only need to add ``$`` in
    # front of its symbol. Do that manually so the cashtag sits on the symbol
    # itself rather than before the whole token.
    first_token = tokens[0]
    rest_tokens = tokens[1:]
    # Insert ``$`` before the symbol (the first word of the token).
    first_cashtag = "$" + first_token

    link = f"{_app_url()}/calendar?tab=earnings"

    def _assemble(visible: list[str]) -> str:
        ticker_line = " · ".join(visible)
        return (
            "📋 Preferred issuers reporting today:\n\n"
            f"{ticker_line}\n\n"
            "Earnings can move preferreds too — capital ratios, credit risk, "
            "redemption risk.\n\n"
            "Full earnings calendar:\n"
            f"{link}"
        )

    working = list(rest_tokens)
    dropped = 0
    while True:
        visible = [first_cashtag, *working]
        if dropped:
            visible = [*visible, f"+{dropped} more"]
        body = _assemble(visible)
        if _measure_tweet_len(body) <= _TWEET_LIMIT or not working:
            break
        working.pop()
        dropped += 1

    if _measure_tweet_len(body) > _TWEET_LIMIT:
        return body[:_TWEET_LIMIT]
    return body


def _build_uv_tweet(unusual_volume: list[dict]) -> str | None:
    """Tweet 4: preferreds with unusual volume yesterday → /etf-holdings. None when empty."""
    items = [u for u in unusual_volume if u.get("symbol") and u.get("ratio") is not None]
    if not items:
        return None

    link = f"{_app_url()}/etf-holdings"

    def _line(idx: int, u: dict) -> str:
        sym = u["symbol"]
        ratio_str = f"{u['ratio']:.1f}×"
        token = f"${sym}" if idx == 0 else sym
        return f"{token} — {ratio_str} avg"

    # Try top-3, then top-2, then top-1 if needed to fit.
    for cap in (3, 2, 1):
        lines = [_line(i, u) for i, u in enumerate(items[:cap])]
        body = (
            "🔊 Preferreds with unusual volume yesterday:\n\n"
            + "\n".join(lines)
            + "\n\n"
            "Often a tell for ETF rebalance flows.\n\n"
            "See which ETFs hold each preferred:\n"
            f"{link}"
        )
        if _measure_tweet_len(body) <= _TWEET_LIMIT:
            return body

    return body[:_TWEET_LIMIT] if body else None


def _build_catalysts_tweet(eco: list[dict], news: list[dict]) -> str | None:
    """
    Tweet 5: today's macro + news catalysts → /news.

    Prefers up to 2 econ lines; falls back to up to 2 news headline previews
    when econ is empty. None when both are empty.
    """
    if not eco and not news:
        return None

    link = f"{_app_url()}/news"

    bullets: list[str] = []
    if eco:
        for ev in eco[:2]:
            t = ev.get("time") or "TBD"
            title = (ev.get("title") or "").strip()
            bullets.append(f"• {t} ET — {title}" if title else f"• {t} ET")
    else:
        for item in news[:2]:
            headline = (item.get("headline") or "").strip()
            if not headline:
                continue
            if len(headline) > 90:
                headline = headline[:87].rstrip() + "…"
            bullets.append(f"• {headline}")

    if not bullets:
        return None

    # Figure out an optional cashtag from the first tagged news ticker.
    primary_ticker: str | None = None
    if news:
        tagged = news[0].get("affected_tickers") or news[0].get("tagged_symbols") or []
        if tagged:
            primary_ticker = tagged[0]

    header = "⚠️ Today's catalysts:"
    if primary_ticker:
        header = f"⚠️ Today's catalysts — watch ${primary_ticker}:"

    body = (
        f"{header}\n\n"
        + "\n".join(bullets)
        + "\n\n"
        "Rates and headlines move preferred yields. Live news & impact:\n"
        f"{link}"
    )

    # Overflow protection: drop the second bullet if we're over the limit.
    if _measure_tweet_len(body) > _TWEET_LIMIT and len(bullets) > 1:
        body = (
            f"{header}\n\n"
            + bullets[0]
            + "\n\n"
            "Rates and headlines move preferred yields. Live news & impact:\n"
            f"{link}"
        )

    if _measure_tweet_len(body) > _TWEET_LIMIT:
        return body[:_TWEET_LIMIT]
    return body


def _build_cta_tweet() -> str:
    """Tweet 6: soft sign-up CTA → /pricing. Always returns a string."""
    link = f"{_app_url()}/pricing"
    body = (
        "💡 Want this every morning at 7:35 ET?\n\n"
        "Screener · ETF holdings · Yield calculator · Live news\n"
        "One dashboard built for preferred-stock traders.\n\n"
        f"Start free → {link}"
    )
    return body


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------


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

    async def post_tweet(
        self, text: str, in_reply_to_tweet_id: str | None = None
    ) -> str | None:
        """Post a tweet and return the tweet ID, or None if not configured.

        Runs the blocking tweepy call in a worker thread so async callers
        (including the event-driven dispatcher fired from classifier jobs)
        don't stall the event loop while the HTTP round-trip completes.

        When ``in_reply_to_tweet_id`` is given, the tweet is posted as a
        reply, which is how X constructs threads from the authoring side.
        """
        if self._client is None:
            logger.debug("Twitter credentials not configured; skipping tweet.")
            return None
        try:
            if in_reply_to_tweet_id is not None:
                response = await asyncio.to_thread(
                    self._client.create_tweet,
                    text=text,
                    in_reply_to_tweet_id=in_reply_to_tweet_id,
                )
            else:
                response = await asyncio.to_thread(
                    self._client.create_tweet, text=text
                )
            tweet_id = str(response.data["id"])
            logger.info("Tweet posted successfully: id=%s", tweet_id)
            return tweet_id
        except tweepy.TweepyException as exc:
            logger.error("Failed to post tweet: %s", exc)
            raise

    async def post_thread(self, tweets: list[str]) -> list[str]:
        """
        Post a sequence of tweets as a reply-chained thread.

        Returns the list of successfully posted tweet IDs. If any mid-thread
        post fails, the error is logged and posting stops immediately so we
        never end up with a reply whose parent never got created. The list
        of IDs posted before the failure is still returned so callers can
        record partial success for observability.
        """
        if self._client is None:
            logger.debug("Twitter credentials not configured; skipping thread.")
            return []

        posted: list[str] = []
        parent_id: str | None = None
        for idx, text in enumerate(tweets):
            try:
                tweet_id = await self.post_tweet(text, in_reply_to_tweet_id=parent_id)
            except tweepy.TweepyException as exc:
                logger.error(
                    "Thread post failed at tweet %d/%d: %s — stopping thread.",
                    idx + 1,
                    len(tweets),
                    exc,
                )
                return posted
            if not tweet_id:
                return posted
            posted.append(tweet_id)
            parent_id = tweet_id
        return posted

    async def post_morning_report_tweet(self, report_data: dict[str, Any]) -> str | None:
        """
        Compose and post the daily Pre-Market thread.

        Returns the ID of the root tweet (Tweet 1) on success, or None when no
        content was worth posting (e.g. every section empty) or credentials
        are missing. Individual tweets adapt to available data — the minimum
        thread is Hook + CTA (2 tweets, only when at least one content
        section is populated); the maximum is 6 tweets.
        """
        if self._client is None:
            logger.debug(
                "Twitter credentials not configured; skipping morning report thread."
            )
            return None

        report_date: str = report_data.get("report_date", "")
        ex_div_today: list[dict] = report_data.get("ex_div_today") or []
        earnings_today: list[dict] = report_data.get("earnings_today") or []
        unusual_volume: list[dict] = report_data.get("unusual_volume") or []
        eco: list[dict] = report_data.get("economic_events") or []
        news: list[dict] = report_data.get("high_impact_news") or []

        # Content tweets (in order). Hook and CTA are added last so we can
        # decide whether to post them based on whether any content exists.
        ex_div_tw = _build_ex_div_tweet(ex_div_today)
        earnings_tw = _build_earnings_tweet(earnings_today)
        uv_tw = _build_uv_tweet(unusual_volume)
        catalysts_tw = _build_catalysts_tweet(eco, news)

        content_tweets = [
            t for t in (ex_div_tw, earnings_tw, uv_tw, catalysts_tw) if t is not None
        ]

        if not content_tweets:
            logger.info(
                "Morning report has no content sections for %s; skipping thread.",
                report_date,
            )
            return None

        counts = {
            "ex_div_today": len(ex_div_today),
            "earnings_today": len(earnings_today),
            "economic": len(eco),
        }
        hook = _build_hook_tweet(report_date, counts)
        cta = _build_cta_tweet()

        thread = [hook, *content_tweets, cta]

        logger.info(
            "Posting Pre-Market thread: %d tweets (ex_div=%s earnings=%s uv=%s "
            "catalysts=%s)",
            len(thread),
            bool(ex_div_tw),
            bool(earnings_tw),
            bool(uv_tw),
            bool(catalysts_tw),
        )

        posted_ids = await self.post_thread(thread)
        if not posted_ids:
            return None
        logger.info(
            "Pre-Market thread posted: root=%s, total=%d/%d tweets.",
            posted_ids[0],
            len(posted_ids),
            len(thread),
        )
        return posted_ids[0]


twitter_service = TwitterService()
