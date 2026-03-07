import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi import Response

from routers import maps
from services.fmp_service import FMPPriceQuote


def test_build_map_items_cleans_names_and_attaches_quotes() -> None:
    rows = [
        SimpleNamespace(
            common_stock_symbol="ABR",
            company_name=(
                "Arbor Realty Trust, Inc. 6.375% Series D Cumulative Redeemable Preferred Stock"
            ),
            gics_industry="REIT - Mortgage",
            preferred_count=3,
            avg_preferred_cy="8.3900",
            avg_preferred_ytw="8.4000",
        ),
        SimpleNamespace(
            common_stock_symbol="BAC",
            company_name="Bank of America Corp 4.25% Series QQ Preferred Stock",
            gics_industry="Banks - Regional",
            preferred_count=2,
            avg_preferred_cy=None,
            avg_preferred_ytw=None,
        ),
    ]
    quote_map = {
        "ABR": FMPPriceQuote(
            symbol="ABR",
            fmp_symbol="ABR",
            price=14.52,
            change=0.18,
            change_pct=1.25,
            volume=1000,
            day_high=None,
            day_low=None,
            year_high=None,
            year_low=None,
            market_cap=1_800_000_000.0,
            prev_close=None,
            open=None,
            avg50=None,
            avg200=None,
            timestamp=datetime.now(tz=timezone.utc),
        )
    }

    items = maps._build_map_items(rows, quote_map)

    assert [item.common_stock_symbol for item in items] == ["BAC", "ABR"]
    assert items[1].company_name == "Arbor Realty Trust, Inc."
    assert items[1].common_stock_price == 14.52
    assert items[1].common_stock_change_pct == 1.25
    assert items[1].market_cap == 1_800_000_000.0
    assert items[1].avg_preferred_cy == 8.39
    assert items[1].avg_preferred_ytw == 8.4
    assert items[0].company_name == "Bank of America Corp"
    assert items[0].common_stock_price is None


def test_get_common_stock_map_sets_cache_header_and_returns_payload(monkeypatch) -> None:
    rows = [
        SimpleNamespace(
            common_stock_symbol="WFC",
            company_name="Wells Fargo & Co 4.75% Preferred Stock",
            gics_industry="Banks - Regional",
            preferred_count=4,
            avg_preferred_cy="7.1234",
            avg_preferred_ytw="7.5678",
        )
    ]

    class FakeResult:
        def all(self):
            return rows

    class FakeDB:
        async def execute(self, _stmt):
            return FakeResult()

    quote_map = {
        "WFC": FMPPriceQuote(
            symbol="WFC",
            fmp_symbol="WFC",
            price=72.34,
            change=0.44,
            change_pct=0.61,
            volume=500,
            day_high=None,
            day_low=None,
            year_high=None,
            year_low=None,
            market_cap=225_000_000_000.0,
            prev_close=None,
            open=None,
            avg50=None,
            avg200=None,
            timestamp=datetime.now(tz=timezone.utc),
        )
    }

    monkeypatch.setattr(maps, "_build_quote_map", lambda _symbols: quote_map)

    response = Response()
    payload = asyncio.run(maps.get_common_stock_map(response=response, db=FakeDB()))

    assert response.headers["Cache-Control"] == "max-age=120, stale-while-revalidate=60"
    assert len(payload.data) == 1
    assert payload.data[0].common_stock_symbol == "WFC"
    assert payload.data[0].company_name == "Wells Fargo & Co"
    assert payload.data[0].preferred_count == 4
    assert payload.data[0].common_stock_price == 72.34
    assert payload.data[0].common_stock_change_pct == 0.61
    assert payload.data[0].market_cap == 225_000_000_000.0
    assert payload.data[0].avg_preferred_cy == 7.1234
    assert payload.data[0].avg_preferred_ytw == 7.5678
