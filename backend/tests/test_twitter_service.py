"""
Unit tests for TwitterService.

Covers:
- post_morning_report_tweet: no-op when credentials absent
- Composed body ≤ 280 characters
- At most one cashtag ($SYM) in the whole body; ex-div and earnings follow the
  one-cashtag rule (earnings plain when ex-div is present)
- No 'https://' URL in the body (Phase 7)
- BMO/AMC badges derived from timing strings
- Economic events count line included
- Long body is trimmed at '|' boundaries, still ≤ 280 chars
- post_tweet returns None when unconfigured

The real tweepy.Client is never instantiated; _has_twitter_credentials() is
patched to False so TwitterService.__init__ leaves self._client = None.
"""

from __future__ import annotations

import asyncio
import sys
import types
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# tweepy is an optional production dependency that may not exist in the test
# environment.  Stub out the minimum surface the service imports before we
# load the module.
if "tweepy" not in sys.modules:
    _tweepy_stub = types.ModuleType("tweepy")
    _tweepy_stub.Client = MagicMock  # type: ignore[attr-defined]
    _tweepy_stub.TweepyException = Exception  # type: ignore[attr-defined]
    sys.modules["tweepy"] = _tweepy_stub

import services.twitter_service as ts_mod
from services.twitter_service import TwitterService, _TWEET_LIMIT


def _run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# Helper: build a TwitterService with no live credentials
# ---------------------------------------------------------------------------

def _unconfigured_service() -> TwitterService:
    with patch.object(ts_mod, "_has_twitter_credentials", return_value=False):
        return TwitterService()


def _configured_service(tweet_id: str = "123") -> tuple[TwitterService, MagicMock]:
    """Return a service whose tweepy client is a MagicMock."""
    mock_client = MagicMock()
    mock_client.create_tweet = MagicMock(return_value=MagicMock(data={"id": tweet_id}))

    with patch.object(ts_mod, "_has_twitter_credentials", return_value=True):
        with patch("tweepy.Client", return_value=mock_client):
            svc = TwitterService()
    return svc, mock_client


# ---------------------------------------------------------------------------
# Helper: minimal report payload
# ---------------------------------------------------------------------------

def _report(
    report_date: str = "2026-04-16",
    ex_div: list | None = None,
    earnings: list | None = None,
    eco: list | None = None,
) -> dict:
    return {
        "report_date": report_date,
        "ex_div_today": ex_div if ex_div is not None else [{"symbol": "NEEPM"}, {"symbol": "BAC-L"}],
        "earnings_today": earnings if earnings is not None else [],
        "economic_events": eco if eco is not None else [],
    }


# ---------------------------------------------------------------------------
# post_tweet — unconfigured no-op
# ---------------------------------------------------------------------------

class TestPostTweet:
    def test_returns_none_when_unconfigured(self):
        svc = _unconfigured_service()
        result = _run(svc.post_tweet("hello"))
        assert result is None

    def test_returns_tweet_id_when_configured(self):
        svc, mock_client = _configured_service(tweet_id="999")
        result = _run(svc.post_tweet("hello world"))
        assert result == "999"


# ---------------------------------------------------------------------------
# post_morning_report_tweet — no-op path
# ---------------------------------------------------------------------------

class TestMorningReportTweetNoOp:
    def test_returns_none_when_unconfigured(self):
        svc = _unconfigured_service()
        result = _run(svc.post_morning_report_tweet(_report()))
        assert result is None


# ---------------------------------------------------------------------------
# post_morning_report_tweet — content correctness
# ---------------------------------------------------------------------------

class TestMorningReportTweetContent:
    def _compose(self, **kwargs) -> str:
        """Capture the text passed to post_tweet."""
        svc = _unconfigured_service()
        captured: list[str] = []

        async def _fake_post_tweet(text: str):
            captured.append(text)
            return "fake-id"

        svc._client = object()  # make is_configured True
        svc.post_tweet = _fake_post_tweet  # type: ignore[method-assign]
        _run(svc.post_morning_report_tweet(_report(**kwargs)))
        return captured[0] if captured else ""

    def test_length_within_limit(self):
        text = self._compose()
        assert len(text) <= _TWEET_LIMIT

    def test_no_url_in_body(self):
        text = self._compose()
        assert "https://" not in text
        assert "http://" not in text

    def test_cash_tagged_ex_div_symbols(self):
        text = self._compose(ex_div=[{"symbol": "NEEPM"}, {"symbol": "BAC-L"}])
        assert text.count("$") == 1
        assert "$NEEPM" in text
        assert "$BAC-L" not in text
        assert "BAC-L" in text

    def test_only_first_ex_div_ticker_is_cashtag(self):
        text = self._compose(ex_div=[{"symbol": "A"}, {"symbol": "B"}])
        assert text.count("$") == 1
        assert "$A" in text
        assert "$B" not in text
        assert " B" in text

    def test_earnings_are_plain_when_ex_div_present(self):
        text = self._compose(
            ex_div=[{"symbol": "SB"}],
            earnings=[{"symbol": "X"}, {"symbol": "Y"}],
        )
        assert text.count("$") == 1
        assert "$SB" in text
        assert "$X" not in text
        assert "$Y" not in text

    def test_earnings_first_cashtag_when_no_ex_div(self):
        text = self._compose(
            ex_div=[],
            earnings=[{"symbol": "X"}, {"symbol": "Y"}],
        )
        assert text.count("$") == 1
        assert "$X" in text
        assert "$Y" not in text
        assert " Y" in text

    def test_cash_tagged_earnings_symbols(self):
        text = self._compose(
            ex_div=[],
            earnings=[{"symbol": "JPM", "timing": "Pre-Market"}],
        )
        assert "$JPM" in text

    def test_bmo_badge_for_pre_market(self):
        text = self._compose(
            ex_div=[],
            earnings=[{"symbol": "JPM", "timing": "Pre-Market"}],
        )
        assert "[BMO]" in text

    def test_amc_badge_for_after_hours(self):
        text = self._compose(
            ex_div=[],
            earnings=[{"symbol": "MSFT", "timing": "After-Hours"}],
        )
        assert "[AMC]" in text

    def test_no_badge_for_unknown_timing(self):
        text = self._compose(
            ex_div=[],
            earnings=[{"symbol": "X", "timing": None}],
        )
        assert "[BMO]" not in text
        assert "[AMC]" not in text

    def test_eco_event_count_included(self):
        eco = [{"title": "CPI"}, {"title": "PPI"}, {"title": "Retail Sales"}]
        text = self._compose(eco=eco)
        assert "3 high-impact events" in text

    def test_eco_single_event_singular(self):
        text = self._compose(eco=[{"title": "CPI"}])
        assert "1 high-impact event" in text
        assert "events" not in text.split("1 high-impact event")[1].split("|")[0]

    def test_date_in_body(self):
        text = self._compose()
        assert "2026-04-16" in text

    def test_empty_payload_still_within_limit(self):
        svc = _unconfigured_service()
        captured: list[str] = []

        async def _fake_post_tweet(text: str):
            captured.append(text)
            return "x"

        svc._client = object()
        svc.post_tweet = _fake_post_tweet  # type: ignore[method-assign]
        _run(svc.post_morning_report_tweet({
            "report_date": "2026-04-16",
            "ex_div_today": [],
            "earnings_today": [],
            "economic_events": [],
        }))
        assert len(captured[0]) <= _TWEET_LIMIT

    def test_many_symbols_trims_to_limit(self):
        # Stuff 20 ex-div tickers to force trimming
        ex_div = [{"symbol": f"LONGTICKERX{i}"} for i in range(20)]
        text = self._compose(ex_div=ex_div)
        assert len(text) <= _TWEET_LIMIT
