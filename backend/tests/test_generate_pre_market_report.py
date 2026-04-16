"""
Unit tests for generate_pre_market_report job.

Covers:
- Happy path: all data sources return data → upsert called, stats populated
- FMP raises → economic_events=[] and timing_map={}, job still upserts
- Each DB query raises → matching list empty, stats.errors populated
- Discord/Twitter dispatch side effects don't prevent upsert
- _normalize_earnings_timing label mapping
- _render_markdown: sections present based on payload
- _fetch_economic_events_today: filters to US HIGH events for today only

No live DB or HTTP — session/FMP are fully mocked.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import jobs.generate_pre_market_report as job_mod
from jobs.generate_pre_market_report import (
    ReportJobResult,
    _normalize_earnings_timing,
    _render_markdown,
    _fetch_economic_events_today,
    _fmt_econ_value,
)


def _run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# Fake async session / session maker
# ---------------------------------------------------------------------------

class _FakeResult:
    def __init__(self, rows=None, scalar_value=None):
        self._rows = rows or []
        self._scalar_value = scalar_value

    def all(self):
        return self._rows

    def scalar(self):
        return self._scalar_value


class _FakeSession:
    def __init__(self, execute_results=None, commit_raises=None):
        self._results = list(execute_results or [])
        self._commit_raises = commit_raises
        self.committed = False
        self.executed_count = 0

    async def execute(self, _stmt):
        self.executed_count += 1
        if self._results:
            r = self._results.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        return _FakeResult()

    async def commit(self):
        if self._commit_raises:
            raise self._commit_raises
        self.committed = True

    async def rollback(self):
        pass


def _session_maker(*sessions):
    """Returns a job_session_maker that yields from *sessions in order."""
    sessions_iter = iter(sessions)

    @asynccontextmanager
    async def _ctx():
        yield next(sessions_iter)

    def _factory():
        return _ctx()

    return _factory


# ---------------------------------------------------------------------------
# Pure helper tests
# ---------------------------------------------------------------------------

class TestNormalizeEarningsTiming:
    def test_bmo_variants(self):
        for raw in ("bmo", "BMO", "before-market", "BeforeMarket", "Pre-Market", "premarket"):
            assert _normalize_earnings_timing(raw) == "Pre-Market", f"Failed for {raw!r}"

    def test_amc_variants(self):
        for raw in ("amc", "AMC", "after-market", "AfterMarket", "After-Hours", "afterhours"):
            assert _normalize_earnings_timing(raw) == "After-Hours", f"Failed for {raw!r}"

    def test_during_market(self):
        for raw in ("dmh", "DMH", "during market hours"):
            assert _normalize_earnings_timing(raw) == "During Market", f"Failed for {raw!r}"

    def test_tba_returns_none(self):
        for raw in ("--", "tba", "TBD", "unknown", ""):
            assert _normalize_earnings_timing(raw) is None, f"Failed for {raw!r}"

    def test_none_input(self):
        assert _normalize_earnings_timing(None) is None

    def test_unknown_passthrough(self):
        assert _normalize_earnings_timing("IntradaySession") == "IntradaySession"


class TestFmtEconValue:
    def test_none(self):
        assert _fmt_econ_value(None) == "—"

    def test_millions(self):
        assert _fmt_econ_value(1_500_000) == "1.50M"

    def test_thousands(self):
        assert _fmt_econ_value(300_000) == "300.0K"

    def test_double_digit(self):
        assert _fmt_econ_value(15.5) == "15.5"

    def test_small(self):
        assert _fmt_econ_value(2.4) == "2.40"


# ---------------------------------------------------------------------------
# _render_markdown
# ---------------------------------------------------------------------------

class TestRenderMarkdown:
    def _base(self, **overrides) -> dict:
        base = {
            "report_date": "2026-04-16",
            "ex_div_today": [],
            "ex_div_tomorrow": [],
            "earnings_today": [],
            "earnings_tomorrow": [],
            "unusual_volume": [],
            "economic_events": [],
            "high_impact_news": [],
            "high_impact_sec": [],
        }
        base.update(overrides)
        return base

    def test_header_contains_date(self):
        md = _render_markdown(self._base())
        assert "# Pre-Market Report — 2026-04-16" in md

    def test_ex_div_section_present(self):
        data = self._base(ex_div_today=[{"symbol": "NEEPM", "name": "NEEPM", "amount": 0.375, "payment_date": None}])
        md = _render_markdown(data)
        assert "Going Ex-Dividend Today" in md
        assert "NEEPM" in md

    def test_earnings_section_present(self):
        data = self._base(earnings_today=[{"symbol": "BAC", "name": "Bank of America", "timing": "Pre-Market", "eps_estimated": None, "preferred_count": 3}])
        md = _render_markdown(data)
        assert "Earnings Today" in md
        assert "BAC" in md
        assert "Pre-Market" in md

    def test_unusual_volume_section_present(self):
        data = self._base(unusual_volume=[{
            "symbol": "PFF", "name": "PFF", "volume": 12000, "ratio": 3.1,
            "close": 30.5, "change_pct": 1.2, "price_date": "2026-04-15",
        }])
        md = _render_markdown(data)
        assert "Unusual Volume" in md
        assert "PFF" in md

    def test_economic_events_section_present(self):
        data = self._base(economic_events=[{
            "title": "CPI", "time": "08:30", "impact": "high",
            "forecast": 2.7, "previous": 2.8, "actual": None,
        }])
        md = _render_markdown(data)
        assert "Economic Events" in md
        assert "CPI" in md

    def test_news_sec_section_absent_when_empty(self):
        md = _render_markdown(self._base())
        assert "High-Impact News" not in md

    def test_news_sec_section_present_when_populated(self):
        data = self._base(
            high_impact_news=[{"headline": "Big news", "affected_tickers": []}],
        )
        md = _render_markdown(data)
        assert "High-Impact News" in md


# ---------------------------------------------------------------------------
# _fetch_economic_events_today
# ---------------------------------------------------------------------------

class TestFetchEconomicEventsToday:
    def _make_event(self, ev_date, impact="HIGH", country="US"):
        return SimpleNamespace(
            date=ev_date,
            impact=impact,
            country=country,
            event="CPI",
            estimate=2.7,
            previous=2.8,
            actual=None,
        )

    def test_returns_empty_on_fmp_error(self, monkeypatch):
        monkeypatch.setattr(
            job_mod, "FMPService",
            lambda: (_ for _ in ()).throw(Exception("FMP down"))  # raises on instantiation
        )
        result = _fetch_economic_events_today(date(2026, 4, 16))
        assert result == []

    def test_filters_out_non_us(self, monkeypatch):
        today = date(2026, 4, 16)
        foreign_event = self._make_event(today, country="EU")
        fmp_mock = MagicMock()
        fmp_mock.fetch_economic_calendar.return_value = [foreign_event]
        monkeypatch.setattr(job_mod, "FMPService", lambda: fmp_mock)
        result = _fetch_economic_events_today(today)
        assert result == []

    def test_filters_out_non_high_impact(self, monkeypatch):
        today = date(2026, 4, 16)
        low_event = self._make_event(today, impact="LOW", country="US")
        fmp_mock = MagicMock()
        fmp_mock.fetch_economic_calendar.return_value = [low_event]
        monkeypatch.setattr(job_mod, "FMPService", lambda: fmp_mock)
        result = _fetch_economic_events_today(today)
        assert result == []

    def test_filters_out_other_dates(self, monkeypatch):
        today = date(2026, 4, 16)
        yesterday = date(2026, 4, 15)
        past_event = self._make_event(yesterday, country="US")
        fmp_mock = MagicMock()
        fmp_mock.fetch_economic_calendar.return_value = [past_event]
        monkeypatch.setattr(job_mod, "FMPService", lambda: fmp_mock)
        result = _fetch_economic_events_today(today)
        assert result == []

    def test_returns_us_high_for_today(self, monkeypatch):
        today = date(2026, 4, 16)
        good_event = self._make_event(today, country="US", impact="HIGH")
        fmp_mock = MagicMock()
        fmp_mock.fetch_economic_calendar.return_value = [good_event]
        monkeypatch.setattr(job_mod, "FMPService", lambda: fmp_mock)
        result = _fetch_economic_events_today(today)
        assert len(result) == 1
        assert result[0]["title"] == "CPI"


# ---------------------------------------------------------------------------
# generate_pre_market_report — happy path
# ---------------------------------------------------------------------------

def _make_row(**kwargs):
    """
    Minimal SQLAlchemy-row-like SimpleNamespace.

    Column aliases produced by the queries:
    - earnings query: `func.max(Security.next_eps_estimated).label("eps_estimated")`
      so the row attr is `.eps_estimated`, not `.next_eps_estimated`.
    """
    defaults = {
        "symbol": "NEEPM", "company_name": "NEE Preferred", "amount": 0.375,
        "payment_date": date(2026, 5, 1),
        "common_stock_symbol": "NEE",
        "eps_estimated": None,  # aliased label from the earnings query
        "preferred_count": 2,
        "close": 25.0, "volume": 15000, "avg_volume_10d": 5000,
        "change_pct": 0.5,
    }
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


class TestGeneratePreMarketReportHappyPath:
    """Verify that the job upserts and populates stats when all sources work."""

    def test_upserts_and_returns_stats(self, monkeypatch):
        today = date(2026, 4, 16)

        ex_div_row = _make_row(symbol="NEEPM", amount=0.375, payment_date=date(2026, 5, 1))
        earnings_row = _make_row(
            common_stock_symbol="BAC",
            company_name="Bank of America",
            preferred_count=3,
            eps_estimated=0.85,  # aliased label in the query result row
        )
        uv_max_date = _FakeResult(scalar_value=date(2026, 4, 15))
        uv_rows = _FakeResult(rows=[_make_row(symbol="PFF", volume=20000, avg_volume_10d=5000, close=30.0, change_pct=1.0)])
        news_rows = _FakeResult(rows=[SimpleNamespace(
            id=1, headline="Redemption alert", affected_preferred_tickers=["NEEPM"],
            tagged_symbols=["NEE"], impact_category="redemption_notice", classified_at=datetime.now(timezone.utc),
        )])
        sec_rows = _FakeResult(rows=[SimpleNamespace(
            id=5, symbol="ACM", form_type="8-K",
            impact_reason="ACM redemption announced",
            affected_preferred_tickers=["ACM-A"], impact_category="redemption_notice",
            classified_at=datetime.now(timezone.utc),
        )])

        data_session = _FakeSession(execute_results=[
            _FakeResult(rows=[ex_div_row]),   # ex_div_today
            _FakeResult(rows=[ex_div_row]),   # ex_div_tomorrow
            _FakeResult(rows=[earnings_row]), # earnings_today
            _FakeResult(rows=[earnings_row]), # earnings_tomorrow
            uv_max_date,                      # unusual_volume: MAX date
            uv_rows,                          # unusual_volume: data
            news_rows,                        # high_impact_news
            sec_rows,                         # high_impact_sec
        ])
        upsert_session = _FakeSession()

        monkeypatch.setattr(job_mod, "job_session_maker", _session_maker(data_session, upsert_session))

        # Stub FMP calls to return empty (non-fatal)
        monkeypatch.setattr(job_mod, "_fetch_earnings_timing_map", lambda *a: {})
        monkeypatch.setattr(job_mod, "_fetch_economic_events_today", lambda *a: [])

        # No-op Discord / Twitter services
        monkeypatch.setattr(
            "services.discord_service.discord_service",
            SimpleNamespace(is_configured=False),
            raising=False,
        )

        result = _run(job_mod.generate_pre_market_report())

        assert result.upserted is True
        assert result.ex_div_today_count == 1
        assert result.earnings_today_count == 1
        assert result.unusual_volume_count == 1
        assert result.news_high_count == 1
        assert result.sec_high_count == 1
        assert upsert_session.committed is True


# ---------------------------------------------------------------------------
# Degraded paths
# ---------------------------------------------------------------------------

class TestGeneratePreMarketReportDegradedPaths:
    """FMP failures and per-source DB errors should not abort the upsert."""

    def _run_with_failing_source(self, monkeypatch, failing_index: int):
        """
        Build a session where execute() raises on the *failing_index*-th call
        (0-based).  All other calls return empty results.
        """
        results = []
        for i in range(8):
            if i == failing_index:
                results.append(RuntimeError(f"DB error at index {i}"))
            elif i in (4,):
                # unusual_volume first call returns None scalar (no rows for max date)
                results.append(_FakeResult(scalar_value=None))
            else:
                results.append(_FakeResult(rows=[]))

        data_session = _FakeSession(execute_results=results)
        upsert_session = _FakeSession()

        monkeypatch.setattr(job_mod, "job_session_maker", _session_maker(data_session, upsert_session))
        monkeypatch.setattr(job_mod, "_fetch_earnings_timing_map", lambda *a: {})
        monkeypatch.setattr(job_mod, "_fetch_economic_events_today", lambda *a: [])

        return _run(job_mod.generate_pre_market_report()), upsert_session

    def test_ex_div_today_failure_still_upserts(self, monkeypatch):
        result, upsert = self._run_with_failing_source(monkeypatch, 0)
        assert result.upserted is True
        assert any("ex_div_today" in e for e in result.errors)

    def test_earnings_today_failure_still_upserts(self, monkeypatch):
        result, upsert = self._run_with_failing_source(monkeypatch, 2)
        assert result.upserted is True
        assert any("earnings_today" in e for e in result.errors)

    def test_news_failure_still_upserts(self, monkeypatch):
        # UV max_date query (index 4) returns None → UV data query is skipped.
        # The next execute() call (logical position 5) becomes high_impact_news.
        result, upsert = self._run_with_failing_source(monkeypatch, 5)
        assert result.upserted is True
        assert any("news" in e for e in result.errors)

    def test_sec_failure_still_upserts(self, monkeypatch):
        # Same early-exit logic: sec lands at logical position 6.
        result, upsert = self._run_with_failing_source(monkeypatch, 6)
        assert result.upserted is True
        assert any("sec" in e for e in result.errors)

    def test_fmp_eco_failure_still_upserts(self, monkeypatch):
        data_session = _FakeSession(execute_results=[_FakeResult(rows=[]) for _ in range(8)])
        upsert_session = _FakeSession()
        monkeypatch.setattr(job_mod, "job_session_maker", _session_maker(data_session, upsert_session))
        monkeypatch.setattr(job_mod, "_fetch_earnings_timing_map", lambda *a: {})

        def _eco_fail(_today):
            raise RuntimeError("FMP eco down")

        monkeypatch.setattr(job_mod, "_fetch_economic_events_today", _eco_fail)

        result = _run(job_mod.generate_pre_market_report())
        assert result.upserted is True
        assert any("economic_events" in e for e in result.errors)
        assert result.economic_events_count == 0

    def test_fmp_timing_failure_still_upserts(self, monkeypatch):
        data_session = _FakeSession(execute_results=[_FakeResult(rows=[]) for _ in range(8)])
        upsert_session = _FakeSession()
        monkeypatch.setattr(job_mod, "job_session_maker", _session_maker(data_session, upsert_session))

        def _timing_fail(*a):
            raise RuntimeError("FMP timing down")

        monkeypatch.setattr(job_mod, "_fetch_earnings_timing_map", _timing_fail)
        monkeypatch.setattr(job_mod, "_fetch_economic_events_today", lambda *a: [])

        result = _run(job_mod.generate_pre_market_report())
        assert result.upserted is True
        assert any("earnings_timing" in e for e in result.errors)

    def test_upsert_failure_returns_early(self, monkeypatch):
        data_session = _FakeSession(execute_results=[_FakeResult(rows=[]) for _ in range(8)])
        upsert_session = _FakeSession(commit_raises=RuntimeError("DB full"))
        monkeypatch.setattr(job_mod, "job_session_maker", _session_maker(data_session, upsert_session))
        monkeypatch.setattr(job_mod, "_fetch_earnings_timing_map", lambda *a: {})
        monkeypatch.setattr(job_mod, "_fetch_economic_events_today", lambda *a: [])

        result = _run(job_mod.generate_pre_market_report())
        assert result.upserted is False
        assert any("upsert" in e for e in result.errors)


# ---------------------------------------------------------------------------
# ReportJobResult defaults
# ---------------------------------------------------------------------------

class TestReportJobResultDefaults:
    def test_all_defaults(self):
        r = ReportJobResult()
        assert r.upserted is False
        assert r.discord_posted is False
        assert r.tweet_posted is False
        assert r.errors == []
        assert r.ex_div_today_count == 0
