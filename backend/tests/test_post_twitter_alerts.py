"""
Unit tests for post_twitter_alerts: dispatcher + safety-net poller.

Covers:
- dispatch_high_impact_event outcomes: sent, dedup, cap, failed, not_high,
  missing, not_configured, invalid, and the IntegrityError-as-dedup race path
- schedule_dispatch behavior (no running loop path; running loop creates task)
- safety-net poller tallies and short-circuits on missing credentials
- module constants / scheduler wiring

This repo does not install pytest-asyncio, so every coroutine under test is
driven through the small ``_run`` helper (matches the pattern in
``test_poll_edgar_rss.py``).
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import IntegrityError

import jobs.post_twitter_alerts as twitter_job
from jobs.post_twitter_alerts import (
    TwitterJobResult,
    _build_news_tweet,
    _build_sec_tweet,
    dispatch_high_impact_event,
    post_twitter_alerts,
    schedule_dispatch,
)


# ---------------------------------------------------------------------------
# Async helper (match test_poll_edgar_rss.py convention)
# ---------------------------------------------------------------------------


def _run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# Fake async session / session maker
# ---------------------------------------------------------------------------


class _FakeSession:
    """Minimal AsyncSession stand-in used by dispatcher tests.

    Dispatcher uses ``session.get(Model, id)``, ``session.execute(stmt)``,
    ``session.add(row)``, ``session.commit()``, ``session.rollback()``. All
    calls are recorded; ``commit`` can be configured to raise.
    """

    def __init__(
        self,
        *,
        get_result=None,
        commit_raises: Exception | None = None,
    ) -> None:
        self._get_result = get_result
        self._commit_raises = commit_raises
        self.added: list[object] = []
        self.committed = False
        self.rolled_back = False

    async def get(self, _model, _pk):
        return self._get_result

    async def execute(self, _stmt):
        # Helper DB queries (_count_sent_last_24h / _event_already_logged)
        # are monkeypatched in each test, so this stays dumb.
        mock = MagicMock()
        mock.scalar = MagicMock(return_value=0)
        mock.scalar_one_or_none = MagicMock(return_value=None)
        mock.all = MagicMock(return_value=[])
        return mock

    def add(self, row):
        self.added.append(row)

    async def commit(self):
        if self._commit_raises is not None:
            raise self._commit_raises
        self.committed = True

    async def rollback(self):
        self.rolled_back = True


def _session_maker_returning(session: _FakeSession):
    @asynccontextmanager
    async def _ctx():
        yield session

    def _factory():
        return _ctx()

    return _factory


# ---------------------------------------------------------------------------
# Fake Twitter service (replaces the singleton so we can flip is_configured)
# ---------------------------------------------------------------------------


class _FakeTwitterService:
    """Stand-in for the real TwitterService. is_configured is a plain attribute
    here so tests can toggle it without fighting the @property on the real
    object."""

    def __init__(self, *, is_configured: bool = True, tweet_id: str | None = "tweet-id-123",
                 raises: Exception | None = None) -> None:
        self.is_configured = is_configured
        self._tweet_id = tweet_id
        self._raises = raises
        self.post_tweet = AsyncMock(side_effect=self._post_tweet)
        self.post_calls: list[str] = []

    async def _post_tweet(self, text: str) -> str | None:
        self.post_calls.append(text)
        if self._raises is not None:
            raise self._raises
        return self._tweet_id


@pytest.fixture(autouse=True)
def _reset_twitter_service(monkeypatch):
    """Each test gets a fresh configured fake twitter service by default."""
    fake = _FakeTwitterService(is_configured=True)
    monkeypatch.setattr(twitter_job, "twitter_service", fake)
    return fake


def _fake_news(article_id: int = 42, impact_level: str = "high"):
    return SimpleNamespace(
        id=article_id,
        impact_level=impact_level,
        headline="HIGH IMPACT: ACME redeems Series A",
        affected_preferred_tickers=["ACME-A"],
        tagged_symbols=["ACME"],
    )


def _fake_sec(sec_id: int = 7, impact_level: str = "high"):
    return SimpleNamespace(
        id=sec_id,
        impact_level=impact_level,
        symbol="ACME",
        form_type="8-K",
        impact_category="redemption_notice",
        affected_preferred_tickers=["ACME-A"],
    )


# ---------------------------------------------------------------------------
# dispatch_high_impact_event
# ---------------------------------------------------------------------------


class TestDispatchOutcomes:
    def test_invalid_event_type_returns_invalid(self):
        outcome = _run(dispatch_high_impact_event("bogus", 1))
        assert outcome == "invalid"

    def test_returns_not_configured_when_credentials_absent(self, _reset_twitter_service):
        _reset_twitter_service.is_configured = False
        outcome = _run(dispatch_high_impact_event("news", 1))
        assert outcome == "not_configured"

    def test_missing_row_returns_missing(self, monkeypatch):
        session = _FakeSession(get_result=None)
        monkeypatch.setattr(
            twitter_job, "job_session_maker", _session_maker_returning(session)
        )
        outcome = _run(dispatch_high_impact_event("news", 999))
        assert outcome == "missing"
        assert session.added == []
        assert session.committed is False

    def test_medium_impact_returns_not_high(self, monkeypatch):
        session = _FakeSession(get_result=_fake_news(impact_level="medium"))
        monkeypatch.setattr(
            twitter_job, "job_session_maker", _session_maker_returning(session)
        )
        outcome = _run(dispatch_high_impact_event("news", 1))
        assert outcome == "not_high"
        assert session.added == []

    def test_dedup_when_already_logged(self, monkeypatch, _reset_twitter_service):
        session = _FakeSession(get_result=_fake_news())
        monkeypatch.setattr(
            twitter_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            twitter_job,
            "_event_already_logged",
            AsyncMock(return_value=True),
        )
        outcome = _run(dispatch_high_impact_event("news", 42))
        assert outcome == "dedup"
        assert session.added == []
        assert _reset_twitter_service.post_tweet.await_count == 0

    def test_cap_reached_skips_send(self, monkeypatch, _reset_twitter_service):
        session = _FakeSession(get_result=_fake_news())
        monkeypatch.setattr(
            twitter_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            twitter_job, "_event_already_logged", AsyncMock(return_value=False)
        )
        monkeypatch.setattr(
            twitter_job, "_count_sent_last_24h", AsyncMock(return_value=50)
        )
        monkeypatch.setattr(
            twitter_job.settings, "twitter_daily_cap", 50, raising=False
        )
        outcome = _run(dispatch_high_impact_event("news", 42))
        assert outcome == "cap"
        assert _reset_twitter_service.post_tweet.await_count == 0
        assert session.added == []
        assert session.committed is False

    def test_sent_path_writes_log_row(self, monkeypatch, _reset_twitter_service):
        session = _FakeSession(get_result=_fake_news())
        monkeypatch.setattr(
            twitter_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            twitter_job, "_event_already_logged", AsyncMock(return_value=False)
        )
        monkeypatch.setattr(
            twitter_job, "_count_sent_last_24h", AsyncMock(return_value=0)
        )
        monkeypatch.setattr(
            twitter_job.settings, "twitter_daily_cap", 50, raising=False
        )

        outcome = _run(dispatch_high_impact_event("news", 42))

        assert outcome == "sent"
        assert len(session.added) == 1
        row = session.added[0]
        assert row.event_type == "news"
        assert row.event_id == "news_42"
        assert row.status == "sent"
        assert row.tweet_id == "tweet-id-123"
        assert session.committed is True
        assert _reset_twitter_service.post_tweet.await_count == 1

    def test_failed_path_writes_failed_log_row(self, monkeypatch):
        failing = _FakeTwitterService(raises=RuntimeError("rate limit"))
        monkeypatch.setattr(twitter_job, "twitter_service", failing)

        session = _FakeSession(get_result=_fake_sec())
        monkeypatch.setattr(
            twitter_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            twitter_job, "_event_already_logged", AsyncMock(return_value=False)
        )
        monkeypatch.setattr(
            twitter_job, "_count_sent_last_24h", AsyncMock(return_value=0)
        )
        monkeypatch.setattr(
            twitter_job.settings, "twitter_daily_cap", 50, raising=False
        )

        outcome = _run(dispatch_high_impact_event("sec", 7))

        assert outcome == "failed"
        assert len(session.added) == 1
        row = session.added[0]
        assert row.event_type == "sec"
        assert row.event_id == "sec_7"
        assert row.status == "failed"
        assert row.tweet_id is None
        assert "rate limit" in (row.error_message or "")
        assert session.committed is True

    def test_integrity_error_on_commit_returns_dedup(self, monkeypatch):
        """Trigger-vs-poller race: second caller's commit hits uq_twitter_post_log_event."""
        integrity_err = IntegrityError("stmt", {}, Exception("uq violation"))
        session = _FakeSession(
            get_result=_fake_news(), commit_raises=integrity_err
        )
        monkeypatch.setattr(
            twitter_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            twitter_job, "_event_already_logged", AsyncMock(return_value=False)
        )
        monkeypatch.setattr(
            twitter_job, "_count_sent_last_24h", AsyncMock(return_value=0)
        )
        monkeypatch.setattr(
            twitter_job.settings, "twitter_daily_cap", 50, raising=False
        )

        outcome = _run(dispatch_high_impact_event("news", 42))

        assert outcome == "dedup"
        assert session.rolled_back is True

    def test_never_raises_on_unexpected_error(self, monkeypatch):
        """schedule_dispatch is fire-and-forget — dispatch must swallow everything."""

        def _explode():
            raise RuntimeError("boom")

        monkeypatch.setattr(twitter_job, "job_session_maker", _explode)
        outcome = _run(dispatch_high_impact_event("news", 1))
        assert outcome == "failed"


# ---------------------------------------------------------------------------
# schedule_dispatch
# ---------------------------------------------------------------------------


class TestScheduleDispatch:
    def test_no_running_loop_is_noop(self):
        # Called from sync context — no running loop, should not raise.
        schedule_dispatch("news", 1)

    def test_creates_task_on_running_loop(self, monkeypatch):
        dispatcher = AsyncMock(return_value="sent")
        monkeypatch.setattr(twitter_job, "dispatch_high_impact_event", dispatcher)

        async def _driver():
            schedule_dispatch("news", 42)
            # Yield control so the newly-created task actually runs.
            await asyncio.sleep(0)

        _run(_driver())
        dispatcher.assert_awaited_once_with("news", 42)


# ---------------------------------------------------------------------------
# Safety-net poller
# ---------------------------------------------------------------------------


class TestPoller:
    def test_noop_when_no_events(self, monkeypatch):
        session = _FakeSession()
        monkeypatch.setattr(
            twitter_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            twitter_job, "_load_unposted_news_ids", AsyncMock(return_value=[])
        )
        monkeypatch.setattr(
            twitter_job, "_load_unposted_sec_ids", AsyncMock(return_value=[])
        )

        result = _run(post_twitter_alerts())
        assert result.news_events == 0
        assert result.sec_events == 0
        assert result.tweets_sent == 0

    def test_credentials_absent_still_counts_pending(self, monkeypatch, _reset_twitter_service):
        _reset_twitter_service.is_configured = False
        session = _FakeSession()
        monkeypatch.setattr(
            twitter_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            twitter_job, "_load_unposted_news_ids", AsyncMock(return_value=[1, 2])
        )
        monkeypatch.setattr(
            twitter_job, "_load_unposted_sec_ids", AsyncMock(return_value=[5])
        )

        result = _run(post_twitter_alerts())
        assert result.news_events == 2
        assert result.sec_events == 1
        assert result.tweets_sent == 0

    def test_tallies_dispatch_outcomes(self, monkeypatch):
        session = _FakeSession()
        monkeypatch.setattr(
            twitter_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            twitter_job,
            "_load_unposted_news_ids",
            AsyncMock(return_value=[10, 11, 12]),
        )
        monkeypatch.setattr(
            twitter_job, "_load_unposted_sec_ids", AsyncMock(return_value=[20, 21])
        )
        # Stub dispatcher so we can vary outcomes. 3 news + 2 sec = 5 calls.
        outcomes = iter(["sent", "dedup", "cap", "sent", "failed"])
        monkeypatch.setattr(
            twitter_job,
            "dispatch_high_impact_event",
            AsyncMock(side_effect=lambda *_a, **_k: next(outcomes)),
        )

        result = _run(post_twitter_alerts())
        assert result.tweets_sent == 2
        assert result.tweets_skipped_dedup == 1
        assert result.tweets_skipped_cap == 1
        assert result.tweets_failed == 1
        assert result.errors == ["twitter_post_failed"]


# ---------------------------------------------------------------------------
# Result dataclass / module integrity
# ---------------------------------------------------------------------------


class TestResultDataclass:
    def test_defaults(self):
        r = TwitterJobResult()
        assert r.news_events == 0
        assert r.sec_events == 0
        assert r.tweets_sent == 0
        assert r.tweets_skipped_dedup == 0
        assert r.tweets_skipped_cap == 0
        assert r.tweets_failed == 0
        assert r.errors == []


class TestTweetFormatters:
    """Direct tests for one-cashtag ticker lines in alert tweets."""

    def test_news_common_primary_rest_plain(self, monkeypatch):
        monkeypatch.setattr(twitter_job.settings, "app_url", "https://app.example", raising=False)
        article = SimpleNamespace(
            id=1,
            headline="Test headline",
            tagged_symbols=["ACME", "FOO"],
            affected_preferred_tickers=["ACME-A", "ACME-B"],
        )
        tweet = _build_news_tweet(article)
        assert tweet.count("$") == 1
        assert "$ACME" in tweet
        assert "$FOO" not in tweet
        assert "FOO" in tweet
        assert "ACME-A" in tweet and "$ACME-A" not in tweet

    def test_news_preferred_only_primary_rest_plain(self, monkeypatch):
        monkeypatch.setattr(twitter_job.settings, "app_url", "https://app.example", raising=False)
        article = SimpleNamespace(
            id=2,
            headline="Test",
            tagged_symbols=["ACME-A", "ACME-B"],
            affected_preferred_tickers=["ACME-A", "ACME-B"],
        )
        tweet = _build_news_tweet(article)
        assert tweet.count("$") == 1
        assert "$ACME-A" in tweet
        assert "$ACME-B" not in tweet
        assert "ACME-B" in tweet

    def test_sec_symbol_primary_preferred_plain(self, monkeypatch):
        monkeypatch.setattr(twitter_job.settings, "app_url", "https://app.example", raising=False)
        filing = SimpleNamespace(
            id=3,
            symbol="ACME",
            form_type="8-K",
            impact_category="redemption_notice",
            affected_preferred_tickers=["ACME-A", "ACME-B"],
        )
        tweet = _build_sec_tweet(filing)
        assert tweet.count("$") == 1
        assert "$ACME" in tweet
        assert "$ACME-A" not in tweet
        assert "ACME-A" in tweet

    def test_many_tickers_still_one_cashtag_and_under_limit(self, monkeypatch):
        monkeypatch.setattr(twitter_job.settings, "app_url", "https://a.co", raising=False)
        prefs = [f"P{i:02d}" for i in range(30)]
        article = SimpleNamespace(
            id=99,
            headline="X",
            tagged_symbols=[],
            affected_preferred_tickers=prefs,
        )
        tweet = _build_news_tweet(article)
        assert tweet.count("$") == 1
        assert len(tweet) <= 280


class TestSchedulerWiring:
    """Config-level guardrails for the Twitter poster scheduler.

    We deliberately don't import ``jobs.scheduler`` here; that module pulls in
    ``services.email_service`` which requires the optional ``resend`` package
    that isn't installed in every dev/test environment. The scheduler itself
    is covered by ``test_scheduler.py`` where that dependency exists.
    """

    def test_default_cron_is_ten_minutes(self):
        from config import settings

        assert settings.twitter_post_cron_minute == "*/10"

    def test_default_daily_cap_is_fifty(self):
        from config import settings

        assert settings.twitter_daily_cap == 50

    def test_default_lookback_is_24_hours(self):
        from config import settings

        assert settings.twitter_post_max_lookback_hours == 24
