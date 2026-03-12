from __future__ import annotations

import jobs.scheduler as scheduler


def test_start_scheduler_registers_price_and_dividend_jobs(monkeypatch) -> None:
    class _FakeScheduler:
        def __init__(self, timezone=None):
            self.timezone = timezone
            self.running = False
            self.job_ids: list[str] = []

        def add_job(self, _func, *, id, **_kwargs):  # noqa: A002
            self.job_ids.append(id)

        def start(self):
            self.running = True

        def shutdown(self, wait=False):
            self.running = False

    monkeypatch.setattr(scheduler, "AsyncIOScheduler", _FakeScheduler)
    monkeypatch.setenv("FMP_API_KEY", "test-fmp-key")
    scheduler._scheduler = None

    scheduler.start_scheduler()
    assert scheduler._scheduler is not None
    assert "fetch_prices_market_hours" in scheduler._scheduler.job_ids
    assert "fetch_dividends_daily" in scheduler._scheduler.job_ids
    # fetch_etf_holdings_daily is disabled (scraping ban risk on restarts)

    scheduler.stop_scheduler()
    assert scheduler._scheduler is None
