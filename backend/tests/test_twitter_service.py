"""
Unit tests for TwitterService.

Covers:
- post_tweet: no-op when credentials absent, returns id when configured,
  correctly forwards ``in_reply_to_tweet_id`` for thread replies
- post_thread: chains tweets via ``in_reply_to_tweet_id``, stops cleanly on
  mid-thread failure and returns IDs posted so far
- post_morning_report_tweet: posts a 2–6 tweet marketing thread
  * hook + soft CTA are always added when any content section has data
  * every individual tweet stays within the 280-char X limit (accounting
    for t.co-wrapped URLs as 23 chars each)
  * every content tweet contains at most one '$' cashtag
  * section deep-links point at the right webapp routes
  * fully empty days skip the thread entirely (no tweet posted)

The real tweepy.Client is never instantiated; _has_twitter_credentials() is
patched to False so TwitterService.__init__ leaves self._client = None, and
we swap in a MagicMock client for the configured-path tests.
"""

from __future__ import annotations

import asyncio
import sys
import types
from unittest.mock import MagicMock, patch

# tweepy is an optional production dependency that may not exist in the test
# environment.  Stub out the minimum surface the service imports before we
# load the module.
if "tweepy" not in sys.modules:
    _tweepy_stub = types.ModuleType("tweepy")
    _tweepy_stub.Client = MagicMock  # type: ignore[attr-defined]
    _tweepy_stub.TweepyException = Exception  # type: ignore[attr-defined]
    sys.modules["tweepy"] = _tweepy_stub

import services.twitter_service as ts_mod
from services.twitter_service import (
    TwitterService,
    _TCO_LEN,
    _TWEET_LIMIT,
    _build_catalysts_tweet,
    _build_cta_tweet,
    _build_earnings_tweet,
    _build_ex_div_tweet,
    _build_hook_tweet,
    _build_uv_tweet,
    _measure_tweet_len,
)


def _run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# Test doubles
# ---------------------------------------------------------------------------


def _unconfigured_service() -> TwitterService:
    with patch.object(ts_mod, "_has_twitter_credentials", return_value=False):
        return TwitterService()


def _configured_service(tweet_ids: list[str] | None = None) -> tuple[TwitterService, MagicMock]:
    """Return a service whose tweepy client is a MagicMock.

    ``create_tweet`` returns successive IDs from ``tweet_ids`` (defaults to
    ``["t1", "t2", ..., "t9"]`` for nine-tweet headroom) so multi-call
    threads can be asserted.
    """
    ids = list(tweet_ids) if tweet_ids else [f"t{i}" for i in range(1, 10)]
    mock_client = MagicMock()

    def _create_tweet(*_args, **_kwargs):
        next_id = ids.pop(0) if ids else "tx"
        return MagicMock(data={"id": next_id})

    mock_client.create_tweet = MagicMock(side_effect=_create_tweet)

    with patch.object(ts_mod, "_has_twitter_credentials", return_value=True):
        with patch("tweepy.Client", return_value=mock_client):
            svc = TwitterService()
    return svc, mock_client


# ---------------------------------------------------------------------------
# Sample report_data payloads
# ---------------------------------------------------------------------------


def _report(**overrides) -> dict:
    base = {
        "report_date": "2026-04-21",
        "ex_div_today": [{"symbol": "NEEPM"}, {"symbol": "BAC-L"}],
        "ex_div_tomorrow": [],
        "earnings_today": [
            {"symbol": "JPM", "timing": "Pre Market"},
            {"symbol": "BAC", "timing": "After Market"},
            {"symbol": "C", "timing": ""},
        ],
        "earnings_tomorrow": [],
        "unusual_volume": [
            {"symbol": "ABR-F", "volume": 142_000, "ratio": 3.2},
            {"symbol": "BAC-L", "volume": 89_000, "ratio": 2.8},
            {"symbol": "JPM-M", "volume": 65_000, "ratio": 2.1},
        ],
        "economic_events": [
            {"title": "CPI YoY", "time": "08:30", "forecast": 0.3, "previous": 0.2},
            {"title": "Fed Minutes", "time": "14:00"},
        ],
        "high_impact_news": [
            {
                "headline": "Fed signals earlier rate cut path",
                "affected_tickers": ["SPY"],
            }
        ],
        "high_impact_sec": [],
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# _measure_tweet_len
# ---------------------------------------------------------------------------


class TestMeasureTweetLen:
    def test_counts_urls_as_23_chars(self):
        very_long = "https://example.com/" + "x" * 500
        # Entire URL collapses to 23 chars regardless of its real length.
        assert _measure_tweet_len(very_long) == _TCO_LEN

    def test_counts_non_url_text_verbatim(self):
        text = "hello world"
        assert _measure_tweet_len(text) == len(text)

    def test_mixed_text_and_url(self):
        text = "visit https://example.com now"
        # "visit " (6) + 23 (url) + " now" (4) = 33
        assert _measure_tweet_len(text) == 6 + _TCO_LEN + 4


# ---------------------------------------------------------------------------
# post_tweet
# ---------------------------------------------------------------------------


class TestPostTweet:
    def test_returns_none_when_unconfigured(self):
        svc = _unconfigured_service()
        assert _run(svc.post_tweet("hello")) is None

    def test_returns_tweet_id_when_configured(self):
        svc, _ = _configured_service(tweet_ids=["999"])
        assert _run(svc.post_tweet("hello world")) == "999"

    def test_forwards_in_reply_to_tweet_id(self):
        svc, mock_client = _configured_service(tweet_ids=["123"])
        _run(svc.post_tweet("reply body", in_reply_to_tweet_id="999"))
        kwargs = mock_client.create_tweet.call_args.kwargs
        assert kwargs.get("in_reply_to_tweet_id") == "999"
        assert kwargs.get("text") == "reply body"

    def test_omits_in_reply_to_tweet_id_for_root(self):
        svc, mock_client = _configured_service(tweet_ids=["123"])
        _run(svc.post_tweet("root tweet"))
        kwargs = mock_client.create_tweet.call_args.kwargs
        assert "in_reply_to_tweet_id" not in kwargs


# ---------------------------------------------------------------------------
# post_thread
# ---------------------------------------------------------------------------


class TestPostThread:
    def test_chains_via_in_reply_to(self):
        svc, mock_client = _configured_service(tweet_ids=["a", "b", "c"])
        ids = _run(svc.post_thread(["one", "two", "three"]))
        assert ids == ["a", "b", "c"]

        calls = mock_client.create_tweet.call_args_list
        # First call has no in_reply_to_tweet_id; subsequent calls reply to the
        # previous tweet's id.
        assert "in_reply_to_tweet_id" not in calls[0].kwargs
        assert calls[1].kwargs.get("in_reply_to_tweet_id") == "a"
        assert calls[2].kwargs.get("in_reply_to_tweet_id") == "b"

    def test_stops_on_mid_thread_failure(self):
        svc, mock_client = _configured_service()
        # Second call raises a TweepyException; nothing further should post.
        def _side(*_args, **kwargs):
            if "in_reply_to_tweet_id" not in kwargs:
                return MagicMock(data={"id": "root"})
            raise sys.modules["tweepy"].TweepyException("rate limit")

        mock_client.create_tweet.side_effect = _side

        ids = _run(svc.post_thread(["a", "b", "c"]))
        assert ids == ["root"]
        assert mock_client.create_tweet.call_count == 2  # root + failed reply

    def test_returns_empty_when_unconfigured(self):
        svc = _unconfigured_service()
        assert _run(svc.post_thread(["a", "b"])) == []


# ---------------------------------------------------------------------------
# Pure builder helpers
# ---------------------------------------------------------------------------


class TestBuilders:
    def test_hook_has_no_link_and_no_cashtag(self):
        text = _build_hook_tweet(
            "2026-04-21",
            {"ex_div_today": 6, "earnings_today": 4, "economic": 2},
        )
        assert "https://" not in text
        assert "http://" not in text
        assert "$" not in text
        assert _measure_tweet_len(text) <= _TWEET_LIMIT
        assert "Pre-Market Edge" in text

    def test_hook_handles_empty_counts_with_valid_fallback(self):
        text = _build_hook_tweet(
            "2026-04-21", {"ex_div_today": 0, "earnings_today": 0, "economic": 0}
        )
        # Still produces a well-formed hook (no bullet section) under the limit.
        assert _measure_tweet_len(text) <= _TWEET_LIMIT
        assert "Pre-Market Edge" in text

    def test_ex_div_tweet_one_cashtag_and_calendar_link(self):
        text = _build_ex_div_tweet(
            [{"symbol": "NEEPM"}, {"symbol": "BAC-L"}, {"symbol": "JPM-C"}]
        )
        assert text is not None
        assert text.count("$") == 1
        assert "$NEEPM" in text
        assert "BAC-L" in text and "$BAC-L" not in text
        assert "/calendar" in text and "?tab=" not in text
        assert _measure_tweet_len(text) <= _TWEET_LIMIT

    def test_ex_div_tweet_empty_returns_none(self):
        assert _build_ex_div_tweet([]) is None

    def test_ex_div_tweet_truncates_with_more_counter(self):
        many = [{"symbol": f"SYM{i:02d}"} for i in range(40)]
        text = _build_ex_div_tweet(many)
        assert text is not None
        assert text.count("$") == 1
        assert "+" in text and "more" in text
        assert _measure_tweet_len(text) <= _TWEET_LIMIT

    def test_earnings_tweet_links_to_earnings_tab(self):
        text = _build_earnings_tweet(
            [
                {"symbol": "JPM", "timing": "Pre Market"},
                {"symbol": "BAC", "timing": "After Market"},
                {"symbol": "C", "timing": ""},
            ]
        )
        assert text is not None
        assert text.count("$") == 1
        assert "$JPM" in text and "[BMO]" in text
        assert "BAC" in text and "[AMC]" in text and "$BAC" not in text
        assert "tab=earnings" in text
        assert _measure_tweet_len(text) <= _TWEET_LIMIT

    def test_earnings_tweet_empty_returns_none(self):
        assert _build_earnings_tweet([]) is None

    def test_uv_tweet_links_to_etf_holdings(self):
        text = _build_uv_tweet(
            [
                {"symbol": "ABR-F", "volume": 142_000, "ratio": 3.2},
                {"symbol": "BAC-L", "volume": 89_000, "ratio": 2.8},
                {"symbol": "JPM-M", "volume": 65_000, "ratio": 2.1},
            ]
        )
        assert text is not None
        assert text.count("$") == 1
        assert "$ABR-F" in text
        assert "/etf-holdings" in text
        assert "×" in text  # fancy multiplication sign, not 'x'
        assert _measure_tweet_len(text) <= _TWEET_LIMIT

    def test_uv_tweet_empty_returns_none(self):
        assert _build_uv_tweet([]) is None
        # Also None when symbols are present but ratios are missing.
        assert _build_uv_tweet([{"symbol": "X", "ratio": None}]) is None

    def test_catalysts_tweet_prefers_econ_then_news(self):
        text = _build_catalysts_tweet(
            [{"title": "CPI YoY", "time": "08:30"}],
            [{"headline": "Unrelated", "affected_tickers": []}],
        )
        assert text is not None
        assert "CPI" in text
        assert "/news" in text
        assert _measure_tweet_len(text) <= _TWEET_LIMIT

    def test_catalysts_tweet_news_only_with_cashtag(self):
        text = _build_catalysts_tweet(
            [],
            [{"headline": "Fed signals cut path", "affected_tickers": ["SPY"]}],
        )
        assert text is not None
        assert text.count("$") == 1
        assert "$SPY" in text
        assert "Fed signals cut path" in text
        assert _measure_tweet_len(text) <= _TWEET_LIMIT

    def test_catalysts_tweet_empty_returns_none(self):
        assert _build_catalysts_tweet([], []) is None

    def test_cta_tweet_has_pricing_link_and_no_cashtag(self):
        text = _build_cta_tweet()
        assert "/pricing" in text
        assert "$" not in text
        assert _measure_tweet_len(text) <= _TWEET_LIMIT


# ---------------------------------------------------------------------------
# post_morning_report_tweet — integration
# ---------------------------------------------------------------------------


class TestMorningReportThread:
    def test_returns_none_when_unconfigured(self):
        svc = _unconfigured_service()
        assert _run(svc.post_morning_report_tweet(_report())) is None

    def test_posts_full_thread_on_rich_day(self):
        svc, mock_client = _configured_service()
        root_id = _run(svc.post_morning_report_tweet(_report()))
        assert root_id == "t1"  # root id of the thread
        # 6 tweets: hook + ex_div + earnings + uv + catalysts + cta
        assert mock_client.create_tweet.call_count == 6

        texts = [c.kwargs["text"] for c in mock_client.create_tweet.call_args_list]
        # Every tweet fits under the 280-char limit with URL accounting.
        for t in texts:
            assert _measure_tweet_len(t) <= _TWEET_LIMIT, t
        # Every tweet has at most one cashtag.
        for t in texts:
            assert t.count("$") <= 1, t
        # Deep links are in the right tweets.
        assert "/calendar" in texts[1] and "?tab=" not in texts[1]
        assert "tab=earnings" in texts[2]
        assert "/etf-holdings" in texts[3]
        assert "/news" in texts[4]
        assert "/pricing" in texts[5]

    def test_posts_nothing_on_fully_empty_day(self):
        svc, mock_client = _configured_service()
        empty = _report(
            ex_div_today=[],
            earnings_today=[],
            unusual_volume=[],
            economic_events=[],
            high_impact_news=[],
        )
        assert _run(svc.post_morning_report_tweet(empty)) is None
        assert mock_client.create_tweet.call_count == 0

    def test_skips_empty_sections_but_always_posts_hook_and_cta(self):
        svc, mock_client = _configured_service()
        sparse = _report(
            earnings_today=[],
            unusual_volume=[],
            economic_events=[],
            high_impact_news=[],
        )
        # Only ex_div_today remains populated.
        root_id = _run(svc.post_morning_report_tweet(sparse))
        assert root_id == "t1"
        # hook + ex_div + cta = 3 tweets
        assert mock_client.create_tweet.call_count == 3

    def test_thread_is_chained_via_replies(self):
        svc, mock_client = _configured_service()
        _run(svc.post_morning_report_tweet(_report()))
        calls = mock_client.create_tweet.call_args_list
        assert "in_reply_to_tweet_id" not in calls[0].kwargs
        # Each subsequent tweet replies to the prior tweet's id.
        for i in range(1, len(calls)):
            prior_id = f"t{i}"  # MagicMock returns t1, t2, t3 ...
            assert calls[i].kwargs.get("in_reply_to_tweet_id") == prior_id

    def test_partial_thread_failure_returns_root_id_and_stops(self):
        svc, mock_client = _configured_service()

        tweepy_mod = sys.modules["tweepy"]

        def _side(*_args, **kwargs):
            # Root posts fine; first reply fails.
            if "in_reply_to_tweet_id" not in kwargs:
                return MagicMock(data={"id": "root"})
            raise tweepy_mod.TweepyException("boom")

        mock_client.create_tweet.side_effect = _side

        root_id = _run(svc.post_morning_report_tweet(_report()))
        # Root posted → we return the root id so the job can record partial success.
        assert root_id == "root"
        # We stopped at the failed reply rather than posting further orphans:
        # exactly 2 attempts (root + failed first reply).
        assert mock_client.create_tweet.call_count == 2
