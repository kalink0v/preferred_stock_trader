from __future__ import annotations

from dataclasses import dataclass

import pytest

from jobs import fetch_benchmarks
from services.fred_service import FredServiceError


@dataclass
class _FakeFredService:
    def fetch_latest_sofr(self):
        return None

    def fetch_latest_sofr3m(self):
        return None

    def fetch_latest_treasury_5y(self):
        return None

    def fetch_latest_treasury_10y(self):
        return None

    def fetch_latest_tbill_3m(self):
        return None


@pytest.mark.asyncio
async def test_fetch_benchmarks_uses_retry_sync_for_each_series(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[int, list[float]]] = []

    def _fake_retry_sync(func, *args, **kwargs):
        calls.append((kwargs["max_retries"], kwargs["backoff_delays"]))
        raise FredServiceError("temporary upstream failure")

    monkeypatch.setattr(fetch_benchmarks, "retry_sync", _fake_retry_sync)

    result = await fetch_benchmarks.fetch_and_store_benchmark_rates(
        fred_service=_FakeFredService(),
    )

    assert result.inserted == 0
    assert result.updated == 0
    assert result.failed == 5
    assert len(result.errors) == 5
    assert calls == [(2, [5.0, 15.0])] * 5
