from __future__ import annotations

import asyncio
from datetime import date

from routers import securities
from services.fmp_service import FMPHistoricalPrice


class _FailIfQueriedDB:
    async def execute(self, _stmt):  # noqa: ANN001
        raise AssertionError("DB fallback should not run when Yahoo returns bars")


class _FakeFMP:
    def fetch_historical_prices(self, symbol: str, from_date: str, to_date: str) -> list[FMPHistoricalPrice]:
        _ = (symbol, from_date, to_date)
        return []


class _FakeYahoo:
    def __init__(self, timeout: int = 30) -> None:
        self.timeout = timeout

    def fetch_historical_prices(self, symbol: str, from_date: str, to_date: str) -> list[FMPHistoricalPrice]:
        _ = (symbol, from_date, to_date)
        return [
            FMPHistoricalPrice(date=date(2026, 1, 1), open=8.0, high=9.0, low=7.0, close=8.5, volume=80, vwap=None),
            FMPHistoricalPrice(date=date(2026, 1, 2), open=9.0, high=10.0, low=8.0, close=9.5, volume=90, vwap=None),
        ]


def test_get_security_chart_uses_yahoo_when_fmp_returns_empty(monkeypatch) -> None:
    monkeypatch.setattr(securities, "_get_fmp", lambda: _FakeFMP())
    monkeypatch.setattr(securities, "YahooFinanceService", _FakeYahoo)

    payload = asyncio.run(
        securities.get_security_chart(
            symbol="AGMpH",
            range="1M",
            db=_FailIfQueriedDB(),
        )
    )

    assert payload.symbol == "AGMPH"
    assert payload.source == "yahoo"
    assert len(payload.candles) == 2
