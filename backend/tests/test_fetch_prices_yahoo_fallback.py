from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from jobs import fetch_prices
from services.fmp_service import FMPMultiBatchPriceFetchResult, FMPPriceQuote


class _FakeFMPService:
    def __init__(self, quotes: list[FMPPriceQuote]) -> None:
        self._quotes = quotes

    def fetch_latest_prices_batched(self, symbols: list[str], *, batch_size: int) -> FMPMultiBatchPriceFetchResult:
        _ = (symbols, batch_size)
        return FMPMultiBatchPriceFetchResult(
            quotes=self._quotes,
            errors=[],
            requested_symbols=2,
            batch_size=100,
            batch_count=1,
            fetched_at=datetime.now(tz=timezone.utc),
        )


class _FakeYahooService:
    def __init__(self, timeout: int = 30) -> None:
        self.timeout = timeout

    def fetch_prices_batch(self, symbols: list[str]) -> list[FMPPriceQuote]:
        assert symbols == ["BKpK"]
        return [
            FMPPriceQuote(
                symbol="BKpK",
                fmp_symbol="BK-PK",
                price=20.0,
                change=None,
                change_pct=None,
                volume=None,
                day_high=None,
                day_low=None,
                year_high=None,
                year_low=None,
                market_cap=None,
                prev_close=None,
                open=None,
                avg50=None,
                avg200=None,
                timestamp=datetime.now(tz=timezone.utc),
                source="yahoo",
            )
        ]


def _fmp_quote(symbol: str, fmp_symbol: str) -> FMPPriceQuote:
    return FMPPriceQuote(
        symbol=symbol,
        fmp_symbol=fmp_symbol,
        price=17.5,
        change=None,
        change_pct=None,
        volume=None,
        day_high=None,
        day_low=None,
        year_high=None,
        year_low=None,
        market_cap=None,
        prev_close=None,
        open=None,
        avg50=None,
        avg200=None,
        timestamp=datetime.now(tz=timezone.utc),
        source="fmp",
    )


def test_fetch_prices_for_universe_merges_fmp_and_yahoo(monkeypatch) -> None:
    async def _fake_load_universe_symbols(**_kwargs) -> list[str]:
        return ["ABRpD", "BKpK"]

    monkeypatch.setattr(fetch_prices, "_load_universe_symbols", _fake_load_universe_symbols)
    monkeypatch.setattr(fetch_prices, "YahooFinanceService", _FakeYahooService)

    result = asyncio.run(
        fetch_prices.fetch_prices_for_universe(
            session_maker=None,  # unused due monkeypatch above
            fmp_service=_FakeFMPService([_fmp_quote("ABRpD", "ABR-PD")]),
        )
    )

    assert result.requested_symbols == 2
    assert result.fetched_quotes == 2
    assert len(result.quotes) == 2
    assert result.yahoo_fetched == 1
    assert result.yahoo_symbols == ["BKpK"]
    assert result.missing_symbols == []
    assert result.errors == []


def test_fetch_prices_for_universe_can_disable_yahoo_fallback(monkeypatch) -> None:
    async def _fake_load_universe_symbols(**_kwargs) -> list[str]:
        return ["ABRpD", "BKpK"]

    monkeypatch.setattr(fetch_prices, "_load_universe_symbols", _fake_load_universe_symbols)

    result = asyncio.run(
        fetch_prices.fetch_prices_for_universe(
            session_maker=None,  # unused due monkeypatch above
            fmp_service=_FakeFMPService([_fmp_quote("ABRpD", "ABR-PD")]),
            enable_yahoo_fallback=False,
        )
    )

    assert result.requested_symbols == 2
    assert result.fetched_quotes == 1
    assert len(result.quotes) == 1
    assert result.yahoo_fetched == 0
    assert result.yahoo_symbols == []
    assert result.missing_symbols == ["BKpK"]
