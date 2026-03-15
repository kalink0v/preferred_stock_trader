from __future__ import annotations

import asyncio
from datetime import date

from jobs import backfill_price_history
from services.fmp_service import FMPHistoricalPrice


class _FakeScalarsResult:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self

    def all(self):
        return self._rows


class _FakeSession:
    def __init__(self) -> None:
        self.added = []
        self.commit_calls = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def execute(self, _stmt):
        return _FakeScalarsResult([])

    def add(self, row) -> None:
        self.added.append(row)

    async def commit(self) -> None:
        self.commit_calls += 1


class _FakeSessionMaker:
    def __init__(self) -> None:
        self.session = _FakeSession()

    def __call__(self):
        return self.session


class _FakeFMPService:
    def fetch_historical_prices(self, symbol: str, from_date: str, to_date: str):  # noqa: ANN001
        _ = (symbol, from_date, to_date)
        return []


class _FakeYahooService:
    def __init__(self, timeout: int = 30) -> None:
        self.timeout = timeout

    def fetch_historical_prices(self, symbol: str, from_date: str, to_date: str) -> list[FMPHistoricalPrice]:
        _ = (from_date, to_date)
        if symbol == "AGMpH":
            return [
                FMPHistoricalPrice(date=date(2026, 1, 1), open=8.0, high=9.0, low=7.0, close=8.5, volume=80, vwap=None),
                FMPHistoricalPrice(date=date(2026, 1, 2), open=9.0, high=10.0, low=8.0, close=9.5, volume=90, vwap=None),
            ]
        if symbol == "TYp":
            return [
                FMPHistoricalPrice(date=date(2026, 1, 1), open=40.0, high=41.0, low=39.5, close=40.5, volume=120, vwap=None),
            ]
        return []


def test_backfill_price_history_uses_yahoo_for_empty_fmp_symbols(monkeypatch) -> None:
    async def _fake_load_universe_symbol_ids(**_kwargs) -> dict[str, int]:
        return {"AGMpH": 1, "TYp": 2}

    monkeypatch.setattr(backfill_price_history, "_load_universe_symbol_ids", _fake_load_universe_symbol_ids)
    monkeypatch.setattr(backfill_price_history, "YahooFinanceService", _FakeYahooService)

    session_maker = _FakeSessionMaker()
    result = asyncio.run(
        backfill_price_history.backfill_price_history_52w(
            session_maker=session_maker,
            fmp_service=_FakeFMPService(),
            from_date="2026-01-01",
            to_date="2026-01-31",
        )
    )

    assert result.requested_symbols == 2
    assert result.processed_symbols == 2
    assert result.failed_symbols == []
    assert result.empty_symbols == []
    assert result.yahoo_resolved == 2
    assert result.yahoo_inserted == 3
    assert result.yahoo_updated == 0
    assert result.inserted_rows == 3
    assert all(getattr(row, "source", None) == "yahoo" for row in session_maker.session.added)
