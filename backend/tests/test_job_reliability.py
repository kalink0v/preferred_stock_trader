from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

import jobs.fetch_etf_holdings as etf_job
import jobs.scheduler as scheduler
import services.job_log as job_log_module
from services.circuit_breaker import CircuitBreaker
from services.job_log import JobActivityLog
from services.retry import with_retries


@dataclass
class _FakeFetchResult:
    holdings: list[object]
    errors: list[str]
    snapshot_date: date | None


@pytest.mark.asyncio
async def test_repeated_scraper_failures_open_circuit_and_skip_subsequent_runs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    invesco_calls = 0

    async def _failing_fetch(_symbol: str) -> _FakeFetchResult:
        nonlocal invesco_calls
        invesco_calls += 1
        return _FakeFetchResult(holdings=[], errors=["playwright timeout"], snapshot_date=None)

    state_file = tmp_path / "invesco_state.json"
    state_file.write_text("{}", encoding="utf-8")
    circuit = CircuitBreaker("invesco_scraper", failure_threshold=3, cooldown_seconds=3600, state_files=[state_file])

    monkeypatch.setattr(etf_job, "INVESCO_ETF_SYMBOLS", frozenset({"PGX"}))
    monkeypatch.setattr(etf_job, "ISHARES_ETF_SYMBOLS", frozenset())
    monkeypatch.setattr(etf_job, "FIRST_TRUST_ETF_SYMBOLS", frozenset())
    monkeypatch.setattr(etf_job, "_invesco_circuit", circuit)
    monkeypatch.setattr(etf_job, "fetch_invesco_holdings", _failing_fetch)

    for _ in range(3):
        with pytest.raises(RuntimeError):
            await etf_job._fetch_holdings_for_etf("PGX", fmp_service=None)

    assert circuit.state == "open"
    assert not state_file.exists()

    with pytest.raises(RuntimeError, match="circuit is OPEN"):
        await etf_job._fetch_holdings_for_etf("PGX", fmp_service=None)

    assert invesco_calls == 3


@pytest.mark.asyncio
async def test_timeout_is_logged_and_job_returns_without_reraising(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(scheduler, "_has_fmp_api_key", lambda: True)
    monkeypatch.setitem(scheduler._JOB_TIMEOUTS, "news_fetch", 0.01)

    async def _slow_news_fetch():
        await asyncio.sleep(0.05)
        return None

    monkeypatch.setattr(scheduler, "fetch_and_store_news", _slow_news_fetch)
    record_mock = AsyncMock()
    monkeypatch.setattr(scheduler.job_log, "record", record_mock)

    await scheduler.run_scheduled_news_fetch()

    record_mock.assert_any_call("news_fetch", "scheduled", "error", {}, error_message="Job timed out")


@pytest.mark.asyncio
async def test_retry_succeeds_after_transient_failure_on_second_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0
    delays: list[float] = []

    async def _fake_sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr(asyncio, "sleep", _fake_sleep)

    async def _flaky_call() -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("temporary 503")
        return "ok"

    result = await with_retries(
        _flaky_call,
        max_retries=2,
        backoff_delays=[0.5, 1.0],
        retryable_exceptions=(RuntimeError,),
    )

    assert result == "ok"
    assert calls == 2
    assert delays == [0.5]


@pytest.mark.asyncio
async def test_job_log_fallback_write_does_not_crash_job_flow(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fallback_path = tmp_path / "job_log_fallback.jsonl"
    logger = JobActivityLog()

    class _FailingSessionContext:
        async def __aenter__(self):
            raise RuntimeError("db unavailable")

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(job_log_module, "job_session_maker", lambda: _FailingSessionContext())
    monkeypatch.setattr(job_log_module, "_FALLBACK_LOG_PATH", fallback_path)

    async def _job_flow() -> str:
        await logger.record("benchmarks_fetch", "scheduled", "ok", {"rates": 4})
        return "completed"

    assert await _job_flow() == "completed"
    assert fallback_path.exists()
