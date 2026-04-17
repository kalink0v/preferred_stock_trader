"""
Unit tests for post_discord_alerts: dispatcher + safety-net poller.

Covers:
- dispatch_high_impact_discord_event outcomes: sent, dedup, failed, not_high,
  missing, not_configured, invalid, and the IntegrityError-as-dedup race path
- schedule_discord_dispatch behavior (no running loop path; running loop
  creates a task)
- safety-net poller tallies, and short-circuit when the webhook is absent
- Result dataclass defaults
- Config-level guardrails for the cron cadence / lookback window

This repo does not install pytest-asyncio, so every coroutine under test is
driven through the small ``_run`` helper (matches the pattern in
``test_post_twitter_alerts.py``).
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import IntegrityError

import jobs.post_discord_alerts as discord_job
from jobs.post_discord_alerts import (
    DiscordAlertsJobResult,
    dispatch_high_impact_discord_event,
    post_discord_alerts,
    schedule_discord_dispatch,
)


def _run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# Fake async session / session maker
# ---------------------------------------------------------------------------


class _FakeSession:
    """Minimal AsyncSession stand-in used by dispatcher tests."""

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
# Fake Discord service
# ---------------------------------------------------------------------------


class _FakeDiscordService:
    """Stand-in for the real DiscordService singleton.

    ``alerts_configured`` is a plain attribute here so tests can toggle it
    without fighting the @property on the real object.
    """

    def __init__(
        self,
        *,
        alerts_configured: bool = True,
        returns: bool = True,
        raises: Exception | None = None,
    ) -> None:
        self.alerts_configured = alerts_configured
        self._returns = returns
        self._raises = raises
        self.post_alert_embed = AsyncMock(side_effect=self._post_alert_embed)
        self.calls: list[tuple[str, dict]] = []

    async def _post_alert_embed(self, event_type: str, item: dict) -> bool:
        self.calls.append((event_type, item))
        if self._raises is not None:
            raise self._raises
        return self._returns


@pytest.fixture(autouse=True)
def _reset_discord_service(monkeypatch):
    """Each test gets a fresh configured fake discord service by default."""
    fake = _FakeDiscordService(alerts_configured=True)
    monkeypatch.setattr(discord_job, "discord_service", fake)
    return fake


def _fake_news(article_id: int = 42, impact_level: str = "high"):
    return SimpleNamespace(
        id=article_id,
        impact_level=impact_level,
        headline="HIGH IMPACT: ACME redeems Series A",
        impact_category="redemption_notice",
        affected_preferred_tickers=["ACME-A"],
        tagged_symbols=["ACME"],
        source_url="https://example.com/article",
    )


def _fake_sec(sec_id: int = 7, impact_level: str = "high"):
    return SimpleNamespace(
        id=sec_id,
        impact_level=impact_level,
        symbol="ACME",
        form_type="8-K",
        impact_category="redemption_notice",
        impact_reason="ACME redemption announcement",
        affected_preferred_tickers=["ACME-A"],
        filing_url="https://www.sec.gov/edgar/foo.htm",
    )


# ---------------------------------------------------------------------------
# dispatch_high_impact_discord_event
# ---------------------------------------------------------------------------


class TestDispatchOutcomes:
    def test_invalid_event_type_returns_invalid(self):
        outcome = _run(dispatch_high_impact_discord_event("bogus", 1))
        assert outcome == "invalid"

    def test_returns_not_configured_when_webhook_absent(self, _reset_discord_service):
        _reset_discord_service.alerts_configured = False
        outcome = _run(dispatch_high_impact_discord_event("news", 1))
        assert outcome == "not_configured"

    def test_missing_row_returns_missing(self, monkeypatch):
        session = _FakeSession(get_result=None)
        monkeypatch.setattr(
            discord_job, "job_session_maker", _session_maker_returning(session)
        )
        outcome = _run(dispatch_high_impact_discord_event("news", 999))
        assert outcome == "missing"
        assert session.added == []
        assert session.committed is False

    def test_medium_impact_returns_not_high(self, monkeypatch):
        session = _FakeSession(get_result=_fake_news(impact_level="medium"))
        monkeypatch.setattr(
            discord_job, "job_session_maker", _session_maker_returning(session)
        )
        outcome = _run(dispatch_high_impact_discord_event("news", 1))
        assert outcome == "not_high"
        assert session.added == []

    def test_dedup_when_already_logged(self, monkeypatch, _reset_discord_service):
        session = _FakeSession(get_result=_fake_news())
        monkeypatch.setattr(
            discord_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            discord_job, "_event_already_logged", AsyncMock(return_value=True)
        )
        outcome = _run(dispatch_high_impact_discord_event("news", 42))
        assert outcome == "dedup"
        assert session.added == []
        assert _reset_discord_service.post_alert_embed.await_count == 0

    def test_sent_path_writes_log_row(self, monkeypatch, _reset_discord_service):
        session = _FakeSession(get_result=_fake_news())
        monkeypatch.setattr(
            discord_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            discord_job, "_event_already_logged", AsyncMock(return_value=False)
        )

        outcome = _run(dispatch_high_impact_discord_event("news", 42))

        assert outcome == "sent"
        assert len(session.added) == 1
        row = session.added[0]
        assert row.event_type == "news"
        assert row.event_id == "news_42"
        assert row.status == "sent"
        assert row.error_message is None
        assert session.committed is True
        assert _reset_discord_service.post_alert_embed.await_count == 1
        call_args = _reset_discord_service.calls[0]
        assert call_args[0] == "news"
        payload = call_args[1]
        assert payload["id"] == 42
        assert payload["detail_url"].startswith(discord_job.settings.app_url.rstrip("/"))
        assert payload["detail_url"].endswith("/news/42")
        assert payload["source_url"] == "https://example.com/article"

    def test_sec_sent_path_passes_sec_payload(self, monkeypatch, _reset_discord_service):
        session = _FakeSession(get_result=_fake_sec())
        monkeypatch.setattr(
            discord_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            discord_job, "_event_already_logged", AsyncMock(return_value=False)
        )

        outcome = _run(dispatch_high_impact_discord_event("sec", 7))

        assert outcome == "sent"
        assert _reset_discord_service.calls[0][0] == "sec"
        payload = _reset_discord_service.calls[0][1]
        assert payload["symbol"] == "ACME"
        assert payload["form_type"] == "8-K"
        assert payload["id"] == 7
        assert payload["detail_url"].startswith(discord_job.settings.app_url.rstrip("/"))
        assert payload["detail_url"].endswith("/sec/7")
        assert payload["filing_url"] == "https://www.sec.gov/edgar/foo.htm"

    def test_failed_path_writes_failed_log_row_when_post_raises(self, monkeypatch):
        failing = _FakeDiscordService(raises=RuntimeError("5xx from discord"))
        monkeypatch.setattr(discord_job, "discord_service", failing)

        session = _FakeSession(get_result=_fake_sec())
        monkeypatch.setattr(
            discord_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            discord_job, "_event_already_logged", AsyncMock(return_value=False)
        )

        outcome = _run(dispatch_high_impact_discord_event("sec", 7))

        assert outcome == "failed"
        assert len(session.added) == 1
        row = session.added[0]
        assert row.event_type == "sec"
        assert row.event_id == "sec_7"
        assert row.status == "failed"
        assert "5xx from discord" in (row.error_message or "")
        assert session.committed is True

    def test_failed_path_when_post_returns_false(self, monkeypatch):
        rejecting = _FakeDiscordService(returns=False)
        monkeypatch.setattr(discord_job, "discord_service", rejecting)

        session = _FakeSession(get_result=_fake_news())
        monkeypatch.setattr(
            discord_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            discord_job, "_event_already_logged", AsyncMock(return_value=False)
        )

        outcome = _run(dispatch_high_impact_discord_event("news", 42))

        assert outcome == "failed"
        row = session.added[0]
        assert row.status == "failed"
        assert row.error_message is not None
        assert session.committed is True

    def test_integrity_error_on_commit_returns_dedup(self, monkeypatch):
        """Trigger-vs-poller race: second caller's commit hits uq_discord_post_log_event."""
        integrity_err = IntegrityError("stmt", {}, Exception("uq violation"))
        session = _FakeSession(get_result=_fake_news(), commit_raises=integrity_err)
        monkeypatch.setattr(
            discord_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            discord_job, "_event_already_logged", AsyncMock(return_value=False)
        )

        outcome = _run(dispatch_high_impact_discord_event("news", 42))

        assert outcome == "dedup"
        assert session.rolled_back is True

    def test_never_raises_on_unexpected_error(self, monkeypatch):
        """schedule_discord_dispatch is fire-and-forget — dispatch must swallow everything."""

        def _explode():
            raise RuntimeError("boom")

        monkeypatch.setattr(discord_job, "job_session_maker", _explode)
        outcome = _run(dispatch_high_impact_discord_event("news", 1))
        assert outcome == "failed"


# ---------------------------------------------------------------------------
# schedule_discord_dispatch
# ---------------------------------------------------------------------------


class TestScheduleDispatch:
    def test_no_running_loop_is_noop(self):
        # Called from sync context — no running loop, should not raise.
        schedule_discord_dispatch("news", 1)

    def test_creates_task_on_running_loop(self, monkeypatch):
        dispatcher = AsyncMock(return_value="sent")
        monkeypatch.setattr(
            discord_job, "dispatch_high_impact_discord_event", dispatcher
        )

        async def _driver():
            schedule_discord_dispatch("news", 42)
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
            discord_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            discord_job, "_load_unposted_news_ids", AsyncMock(return_value=[])
        )
        monkeypatch.setattr(
            discord_job, "_load_unposted_sec_ids", AsyncMock(return_value=[])
        )

        result = _run(post_discord_alerts())
        assert result.news_events == 0
        assert result.sec_events == 0
        assert result.alerts_sent == 0

    def test_webhook_absent_still_counts_pending(self, monkeypatch, _reset_discord_service):
        _reset_discord_service.alerts_configured = False
        session = _FakeSession()
        monkeypatch.setattr(
            discord_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            discord_job, "_load_unposted_news_ids", AsyncMock(return_value=[1, 2])
        )
        monkeypatch.setattr(
            discord_job, "_load_unposted_sec_ids", AsyncMock(return_value=[5])
        )

        result = _run(post_discord_alerts())
        assert result.news_events == 2
        assert result.sec_events == 1
        assert result.alerts_sent == 0

    def test_tallies_dispatch_outcomes(self, monkeypatch):
        session = _FakeSession()
        monkeypatch.setattr(
            discord_job, "job_session_maker", _session_maker_returning(session)
        )
        monkeypatch.setattr(
            discord_job,
            "_load_unposted_news_ids",
            AsyncMock(return_value=[10, 11, 12]),
        )
        monkeypatch.setattr(
            discord_job, "_load_unposted_sec_ids", AsyncMock(return_value=[20, 21])
        )
        # Stub dispatcher so we can vary outcomes. 3 news + 2 sec = 5 calls.
        outcomes = iter(["sent", "dedup", "failed", "sent", "dedup"])
        monkeypatch.setattr(
            discord_job,
            "dispatch_high_impact_discord_event",
            AsyncMock(side_effect=lambda *_a, **_k: next(outcomes)),
        )

        result = _run(post_discord_alerts())
        assert result.alerts_sent == 2
        assert result.alerts_skipped_dedup == 2
        assert result.alerts_failed == 1
        assert result.errors == ["discord_post_failed"]


# ---------------------------------------------------------------------------
# Result dataclass / config-level guardrails
# ---------------------------------------------------------------------------


class TestResultDataclass:
    def test_defaults(self):
        r = DiscordAlertsJobResult()
        assert r.news_events == 0
        assert r.sec_events == 0
        assert r.alerts_sent == 0
        assert r.alerts_skipped_dedup == 0
        assert r.alerts_failed == 0
        assert r.errors == []


class TestSchedulerWiring:
    """Config-level guardrails for the Discord poster scheduler.

    We deliberately don't import ``jobs.scheduler`` here; that module pulls
    in optional packages (e.g. ``resend``) that aren't present in every
    dev/test environment. Actual scheduler wiring is covered separately.
    """

    def test_default_cron_is_every_five_minutes(self):
        from config import settings

        assert settings.discord_alert_cron_minute == "*/5"

    def test_default_lookback_is_24_hours(self):
        from config import settings

        assert settings.discord_alert_max_lookback_hours == 24
