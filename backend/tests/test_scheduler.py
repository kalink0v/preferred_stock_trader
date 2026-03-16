from __future__ import annotations

import asyncio

import pytest

import jobs.scheduler as scheduler


def test_start_scheduler_registers_price_and_dividend_jobs(monkeypatch) -> None:
    class _FakeScheduler:
        def __init__(self, timezone=None):
            self.timezone = timezone
            self.running = False
            self.job_ids: list[str] = []
            self.last_shutdown_wait: bool | None = None

        def add_job(self, _func, *, id, **_kwargs):  # noqa: A002
            self.job_ids.append(id)

        def start(self):
            self.running = True

        def shutdown(self, wait=False):
            self.last_shutdown_wait = wait
            self.running = False

    monkeypatch.setattr(scheduler, "AsyncIOScheduler", _FakeScheduler)
    monkeypatch.setattr(scheduler.settings, "fmp_api_key", "test-fmp-key", raising=False)
    monkeypatch.setattr(scheduler.settings, "llm_api_key", None, raising=False)
    scheduler._scheduler = None

    scheduler.start_scheduler()
    assert scheduler._scheduler is not None
    assert "fetch_prices_market_hours" in scheduler._scheduler.job_ids
    assert "fetch_dividends_daily" in scheduler._scheduler.job_ids
    assert "freshness_monitor_market" in scheduler._scheduler.job_ids
    assert "freshness_monitor_hourly" in scheduler._scheduler.job_ids
    # fetch_etf_holdings_daily is disabled (scraping ban risk on restarts)

    fake_scheduler = scheduler._scheduler
    scheduler.stop_scheduler()
    assert fake_scheduler.last_shutdown_wait is True
    assert scheduler._scheduler is None


@pytest.mark.asyncio
async def test_with_timeout_times_out_and_logs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(scheduler._JOB_TIMEOUTS, "test_job", 0.01)

    async def _slow():
        await asyncio.sleep(0.05)
        return "done"

    with pytest.raises(asyncio.TimeoutError):
        await scheduler._with_timeout(_slow(), "test_job")


@pytest.mark.asyncio
async def test_with_timeout_allows_fast_completion(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(scheduler._JOB_TIMEOUTS, "test_job_fast", 5.0)

    async def _fast():
        await asyncio.sleep(0.01)
        return "ok"

    result = await scheduler._with_timeout(_fast(), "test_job_fast")
    assert result == "ok"
