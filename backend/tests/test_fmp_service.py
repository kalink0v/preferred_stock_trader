from __future__ import annotations

import io
from datetime import datetime, timezone
from urllib.error import HTTPError
from unittest.mock import patch

import pytest

from config import settings
from services.fmp_service import (
    FMPBatchPriceFetchResult,
    FMPCompanyProfile,
    FMPDividend,
    FMPEconomicEvent,
    FMPETFHolding,
    FMPHistoricalPrice,
    FMPMultiETFHoldingFetchResult,
    FMPMultiBatchPriceFetchResult,
    FMPNewsArticle,
    FMPPriceQuote,
    FMPService,
    FMPServiceError,
    TransientAPIError,
)


class _FakeCacheClient:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self.store.get(key)

    def setex(self, key: str, _ttl: int, value: str) -> None:
        self.store[key] = value


def test_init_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "fmp_api_key", "", raising=False)
    with pytest.raises(FMPServiceError, match="FMP API key is missing"):
        FMPService()


def test_fetch_latest_price_success() -> None:
    service = FMPService(api_key="test_key")
    payload = [
        {
            "symbol": "ABR-PD",
            "price": 17.41,
            "change": 0.12,
            "changesPercentage": 0.69,
            "volume": 12345,
            "dayHigh": 17.5,
            "dayLow": 17.2,
            "yearHigh": 22.0,
            "yearLow": 15.1,
            "marketCap": 1000000000,
            "previousClose": 17.29,
            "open": 17.3,
            "priceAvg50": 17.0,
            "priceAvg200": 16.8,
            "timestamp": 1700000000,
        }
    ]

    with patch.object(service, "_request_json", return_value=payload):
        quote = service.fetch_latest_price("ABRpD")

    assert isinstance(quote, FMPPriceQuote)
    assert quote.symbol == "ABRpD"
    assert quote.fmp_symbol == "ABR-PD"
    assert quote.price == pytest.approx(17.41)
    assert quote.change == pytest.approx(0.12)
    assert quote.change_pct == pytest.approx(0.69)
    assert quote.volume == 12345
    assert quote.source == "fmp"


def test_fetch_latest_price_preferred_symbol_normalization() -> None:
    service = FMPService(api_key="test_key", price_cache_ttl_seconds=0)
    seen_params: list[dict[str, str]] = []

    def _fake_request(path: str, params: dict[str, str]) -> list[dict[str, object]]:
        seen_params.append(params)
        return [{"symbol": "ABR-PD", "price": 17.5}]

    with patch.object(service, "_request_json", side_effect=_fake_request):
        quote = service.fetch_latest_price("ABRpD")

    assert quote.fmp_symbol == "ABR-PD"
    assert seen_params
    assert seen_params[0]["symbol"] == "ABR-PD"


def test_fetch_latest_price_uses_cache_for_repeat_lookup() -> None:
    service = FMPService(
        api_key="test_key",
        cache_client=_FakeCacheClient(),
        price_cache_ttl_seconds=60,
    )
    payload = [{"symbol": "ABR-PD", "price": 17.5, "timestamp": 1700000000}]

    with patch.object(service, "_request_json", return_value=payload) as mocked_request:
        first = service.fetch_latest_price("ABRpD")
        second = service.fetch_latest_price("ABRpD")

    assert first.price == pytest.approx(17.5)
    assert second.price == pytest.approx(17.5)
    assert mocked_request.call_count == 1


def test_fetch_latest_prices_batch() -> None:
    service = FMPService(api_key="test_key")
    payload = [
        {"symbol": "ABR-PD", "price": 17.5},
        {"symbol": "ACGLN", "price": 18.1},
        {"symbol": "AGNCL", "price": 24.9},
    ]

    with patch.object(service, "_request_json", return_value=payload):
        result = service.fetch_latest_prices_batch(["ABRpD", "ACGLN", "AGNCL"])

    assert isinstance(result, FMPBatchPriceFetchResult)
    assert len(result.quotes) == 3
    assert result.errors == []
    assert isinstance(result.fetched_at, datetime)
    assert result.fetched_at.tzinfo is not None
    assert {q.symbol for q in result.quotes} == {"ABRpD", "ACGLN", "AGNCL"}


def test_fetch_latest_prices_batched_groups_symbols_and_returns_summary() -> None:
    service = FMPService(api_key="test_key")
    seen_chunks: list[list[str]] = []

    def _fake_batch(chunk: list[str]) -> FMPBatchPriceFetchResult:
        seen_chunks.append(chunk)
        return FMPBatchPriceFetchResult(
            quotes=[
                FMPPriceQuote(
                    symbol=symbol,
                    fmp_symbol=symbol,
                    price=10.0,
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
                )
                for symbol in chunk
            ],
            errors=[],
            fetched_at=datetime.now(tz=timezone.utc),
        )

    with patch.object(service, "fetch_latest_prices_batch", side_effect=_fake_batch):
        result = service.fetch_latest_prices_batched(
            ["ABRpD", "ACGLN", "AGNCL", "BACpB", "PFF"],
            batch_size=2,
        )

    assert isinstance(result, FMPMultiBatchPriceFetchResult)
    assert result.requested_symbols == 5
    assert result.batch_size == 2
    assert result.batch_count == 3
    assert len(result.quotes) == 5
    assert result.errors == []
    assert seen_chunks == [["ABRpD", "ACGLN"], ["AGNCL", "BACpB"], ["PFF"]]


def test_fetch_latest_prices_batched_collects_errors_and_continues() -> None:
    service = FMPService(api_key="test_key")

    def _fake_batch(chunk: list[str]) -> FMPBatchPriceFetchResult:
        if chunk[0] == "AGNCL":
            raise FMPServiceError("temporary API issue")
        return FMPBatchPriceFetchResult(
            quotes=[
                FMPPriceQuote(
                    symbol=symbol,
                    fmp_symbol=symbol,
                    price=12.0,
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
                )
                for symbol in chunk
            ],
            errors=[],
            fetched_at=datetime.now(tz=timezone.utc),
        )

    with patch.object(service, "fetch_latest_prices_batch", side_effect=_fake_batch):
        result = service.fetch_latest_prices_batched(
            ["ABRpD", "ACGLN", "AGNCL", "BACpB"],
            batch_size=2,
        )

    assert len(result.quotes) == 2
    assert {quote.symbol for quote in result.quotes} == {"ABRpD", "ACGLN"}
    assert len(result.errors) == 1
    assert "Batch 2 failed" in result.errors[0]
    assert result.batch_count == 2


def test_fetch_latest_prices_batched_rejects_zero_batch_size() -> None:
    service = FMPService(api_key="test_key")
    with pytest.raises(FMPServiceError, match="batch_size must be greater than zero"):
        service.fetch_latest_prices_batched(["ABRpD"], batch_size=0)


def test_fetch_latest_prices_batched_does_not_fallback_missing_symbols() -> None:
    service = FMPService(api_key="test_key")
    batch_payload = FMPBatchPriceFetchResult(
        quotes=[
            FMPPriceQuote(
                symbol="ABRpD",
                fmp_symbol="ABR-PD",
                price=17.0,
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
            )
        ],
        errors=["ACGLN: no batch quote returned for ACGLN"],
        fetched_at=datetime.now(tz=timezone.utc),
    )

    with patch.object(service, "fetch_latest_prices_batch", return_value=batch_payload):
        result = service.fetch_latest_prices_batched(["ABRpD", "ACGLN"], batch_size=2)

    assert len(result.quotes) == 1
    assert {quote.symbol for quote in result.quotes} == {"ABRpD"}
    assert result.errors == ["ACGLN: no batch quote returned for ACGLN"]


def test_fetch_dividends() -> None:
    service = FMPService(api_key="test_key")
    payload = [
        {
            "symbol": "ABR-PD",
            "dividend": 0.3984375,
            "adjDividend": 0.3984375,
            "date": "2025-11-15",
            "paymentDate": "2025-11-30",
            "declarationDate": "2025-10-20",
            "recordDate": "2025-11-16",
            "frequency": "Quarterly",
        }
    ]

    with patch.object(service, "_request_json", return_value=payload):
        dividends = service.fetch_dividends("ABRpD")

    assert len(dividends) == 1
    assert isinstance(dividends[0], FMPDividend)
    assert dividends[0].symbol == "ABR-PD"
    assert dividends[0].amount == pytest.approx(0.3984375)
    assert dividends[0].frequency == "Quarterly"
    assert dividends[0].frequency_per_year == 4


def test_fetch_dividends_uses_preferred_symbol_normalization() -> None:
    service = FMPService(api_key="test_key")
    seen_params: list[dict[str, str]] = []

    def _fake_request(path: str, params: dict[str, str]) -> list[dict[str, object]]:
        seen_params.append(params)
        return [{"symbol": "ABR-PD", "dividend": 0.3984, "date": "2025-11-15"}]

    with patch.object(service, "_request_json", side_effect=_fake_request):
        rows = service.fetch_dividends("ABRpD")

    assert len(rows) == 1
    assert seen_params
    assert seen_params[0]["symbol"] == "ABR-PD"


def test_fetch_dividends_tries_fallback_candidates_when_primary_empty() -> None:
    service = FMPService(api_key="test_key")
    seen_symbols: list[str] = []

    def _fake_request(_path: str, params: dict[str, str]) -> object:
        seen_symbols.append(params["symbol"])
        if params["symbol"] == "ABR-PD":
            return []
        if params["symbol"] == "ABRPPD":
            return [{"symbol": "ABRPPD", "dividend": 0.3984, "date": "2025-11-15"}]
        return []

    with patch.object(service, "_request_json", side_effect=_fake_request):
        rows = service.fetch_dividends("ABR-PD")

    assert len(rows) == 1
    assert seen_symbols[:2] == ["ABR-PD", "ABRPPD"]


def test_fetch_dividends_sorts_desc_and_applies_limit() -> None:
    service = FMPService(api_key="test_key")
    payload = {
        "historical": [
            {"symbol": "ABR-PD", "dividend": 0.39, "date": "2025-08-15", "frequency": "Quarterly"},
            {"symbol": "ABR-PD", "dividend": 0.40, "date": "2025-11-15", "frequency": "Quarterly"},
            {"symbol": "ABR-PD", "dividend": 0.38, "date": "2025-05-15", "frequency": "Quarterly"},
        ]
    }

    with patch.object(service, "_request_json", return_value=payload):
        rows = service.fetch_dividends("ABRpD", limit=2)

    assert [row.ex_date.isoformat() for row in rows if row.ex_date is not None] == [
        "2025-11-15",
        "2025-08-15",
    ]


def test_fetch_dividends_rejects_non_positive_limit() -> None:
    service = FMPService(api_key="test_key")
    with pytest.raises(FMPServiceError, match="limit must be greater than zero"):
        service.fetch_dividends("ABRpD", limit=0)


def test_fetch_historical_prices_parses_rows() -> None:
    service = FMPService(api_key="test_key")
    payload = {
        "historical": [
            {
                "date": "2026-02-28",
                "open": 17.12,
                "high": 17.40,
                "low": 16.98,
                "close": 17.25,
                "volume": 12034,
                "vwap": 17.19,
            },
            {"date": "invalid-date", "close": 17.0},
        ]
    }

    with patch.object(service, "_request_json", return_value=payload):
        rows = service.fetch_historical_prices("ABRpD", "2025-03-01", "2026-03-01")

    assert len(rows) == 1
    assert isinstance(rows[0], FMPHistoricalPrice)
    assert rows[0].close == pytest.approx(17.25)
    assert rows[0].volume == 12034


def test_fetch_etf_holdings() -> None:
    service = FMPService(api_key="test_key")
    payload = [
        {
            "symbol": "ABR-PD",
            "name": "Arbor Realty Trust Preferred D",
            "sharesNumber": 1500000,
            "weightPercentage": 0.56,
            "marketValue": 26100000,
        }
    ]

    with patch.object(service, "_request_json", return_value=payload):
        holdings = service.fetch_etf_holdings("PFF")

    assert len(holdings) == 1
    assert isinstance(holdings[0], FMPETFHolding)
    assert holdings[0].symbol == "ABR-PD"
    assert holdings[0].weight_pct == pytest.approx(0.56)


def test_fetch_etf_holdings_uses_asset_symbol_when_symbol_is_etf_ticker() -> None:
    service = FMPService(api_key="test_key")
    payload = [
        {
            "symbol": "PFF",
            "asset": "BA",
            "name": "BOEING CO",
            "sharesNumber": 8337511,
            "weightPercentage": 4.254,
            "marketValue": 608054677.23,
            "securityCusip": "097023105",
            "isin": "US0970231058",
        }
    ]

    with patch.object(service, "_request_json", return_value=payload):
        holdings = service.fetch_etf_holdings("PFF")

    assert len(holdings) == 1
    assert holdings[0].symbol == "BA"
    assert holdings[0].name == "BOEING CO"
    assert holdings[0].shares == pytest.approx(8337511)
    assert holdings[0].weight_pct == pytest.approx(4.254)
    assert holdings[0].cusip == "097023105"
    assert holdings[0].isin == "US0970231058"


def test_fetch_etf_holdings_rejects_empty_symbol() -> None:
    service = FMPService(api_key="test_key")
    with pytest.raises(FMPServiceError, match="etf_symbol is required"):
        service.fetch_etf_holdings("   ")


def test_fetch_etf_holdings_falls_back_to_secondary_endpoint() -> None:
    service = FMPService(api_key="test_key")
    seen_paths: list[str] = []

    def _fake_request(path: str, params: dict[str, str]) -> object:
        seen_paths.append(path)
        assert params["symbol"] == "PFF"
        if path == "/stable/etf/holdings":
            raise FMPServiceError("temporary upstream issue")
        return [
            {
                "ticker": "ABR-PD",
                "assetName": "Arbor Realty Trust Preferred D",
                "numberOfShares": 1000,
                "holdingPercent": 0.12,
                "market_value": 17500,
            }
        ]

    with patch.object(service, "_request_json", side_effect=_fake_request):
        holdings = service.fetch_etf_holdings("pff")

    assert seen_paths == ["/stable/etf/holdings", "/stable/holdings"]
    assert len(holdings) == 1
    assert holdings[0].symbol == "ABR-PD"
    assert holdings[0].shares == pytest.approx(1000)
    assert holdings[0].weight_pct == pytest.approx(0.12)
    assert holdings[0].market_value == pytest.approx(17500)


def test_fetch_etf_holdings_batch_collects_holdings_and_errors() -> None:
    service = FMPService(api_key="test_key")

    def _fake_fetch(symbol: str) -> list[FMPETFHolding]:
        normalized = symbol.strip().upper()
        if normalized == "PGX":
            raise FMPServiceError("upstream timeout")
        return [
            FMPETFHolding(
                symbol="ABR-PD",
                name="Arbor Realty Trust Preferred D",
                shares=1000.0,
                weight_pct=0.12,
                market_value=17500.0,
            )
        ]

    with patch.object(service, "fetch_etf_holdings", side_effect=_fake_fetch):
        result = service.fetch_etf_holdings_batch(["PFF", "PGX", "PFF"])

    assert isinstance(result, FMPMultiETFHoldingFetchResult)
    assert result.requested_etf_symbols == 2
    assert set(result.holdings_by_etf.keys()) == {"PFF", "PGX"}
    assert len(result.holdings_by_etf["PFF"]) == 1
    assert result.holdings_by_etf["PGX"] == []
    assert len(result.errors) == 1
    assert "PGX: upstream timeout" in result.errors[0]


def test_fetch_all_tracked_etf_holdings_uses_tracked_symbols() -> None:
    service = FMPService(api_key="test_key")

    expected = FMPMultiETFHoldingFetchResult(
        holdings_by_etf={},
        errors=[],
        requested_etf_symbols=14,
        fetched_at=datetime.now(tz=timezone.utc),
    )

    with patch.object(service, "fetch_etf_holdings_batch", return_value=expected) as mocked_batch:
        result = service.fetch_all_tracked_etf_holdings()

    assert result is expected
    mocked_batch.assert_called_once_with(list(service.TRACKED_ETF_SYMBOLS))


def test_fetch_company_profile() -> None:
    service = FMPService(api_key="test_key")
    payload = [
        {
            "symbol": "ABR",
            "companyName": "Arbor Realty Trust, Inc.",
            "marketCap": 2500000000,
            "pe": 8.9,
            "eps": 1.74,
            "dividendYield": 0.12,
            "sharesOutstanding": 190000000,
            "sector": "Real Estate",
            "industry": "REIT - Mortgage",
            "description": "Sample profile",
            "beta": 1.4,
            "range": "10.50-16.20",
        }
    ]

    with patch.object(service, "_request_json", return_value=payload):
        profile = service.fetch_company_profile("ABR")

    assert isinstance(profile, FMPCompanyProfile)
    assert profile.symbol == "ABR"
    assert profile.pe == pytest.approx(8.9)
    assert profile.eps == pytest.approx(1.74)
    assert profile.market_cap == pytest.approx(2500000000)
    assert profile.sector == "Real Estate"


def test_fetch_news_latest() -> None:
    service = FMPService(api_key="test_key")
    payload = [
        {
            "title": "Arbor Realty reports update",
            "text": "Company announced quarterly dividend.",
            "url": "https://example.com/news/abr",
            "site": "ExampleWire",
            "publishedDate": "2026-03-02T14:30:00Z",
            "symbols": "ABR,ABR-PD",
        }
    ]

    with patch.object(service, "_request_json", return_value=payload):
        articles = service.fetch_news(symbols=None, limit=25)

    assert len(articles) == 1
    assert isinstance(articles[0], FMPNewsArticle)
    assert articles[0].title == "Arbor Realty reports update"
    assert articles[0].source == "ExampleWire"
    assert articles[0].symbols == ["ABR", "ABR-PD"]
    assert articles[0].published_at is not None
    assert articles[0].published_at == datetime(2026, 3, 2, 14, 30, tzinfo=timezone.utc)


def test_fetch_news_naive_published_date_is_us_eastern_winter() -> None:
    """FMP often omits offset; naive wall time is America/New_York (EST before DST)."""
    service = FMPService(api_key="test_key")
    payload = [
        {
            "title": "Winter wire",
            "url": "https://example.com/news/1",
            "site": "PR",
            "publishedDate": "2026-03-02T14:30:00",
            "symbol": "FHN",
        }
    ]

    with patch.object(service, "_request_json", return_value=payload):
        articles = service.fetch_news(symbols=["FHN"], limit=10)

    assert len(articles) == 1
    assert articles[0].published_at == datetime(2026, 3, 2, 19, 30, tzinfo=timezone.utc)


def test_fetch_news_naive_published_date_is_us_eastern_summer() -> None:
    """After US DST starts, naive times are interpreted as EDT."""
    service = FMPService(api_key="test_key")
    payload = [
        {
            "title": "Summer wire",
            "url": "https://example.com/news/2",
            "site": "PR",
            "publishedDate": "2026-04-15T10:00:00",
            "symbol": "FHN",
        }
    ]

    with patch.object(service, "_request_json", return_value=payload):
        articles = service.fetch_news(symbols=["FHN"], limit=10)

    assert len(articles) == 1
    assert articles[0].published_at == datetime(2026, 4, 15, 14, 0, tzinfo=timezone.utc)


def test_fetch_economic_calendar_parses_extended_fields() -> None:
    service = FMPService(api_key="test_key")
    payload = [
        {
            "date": "2024-03-01 03:35:00",
            "country": "US",
            "event": "ISM Manufacturing PMI",
            "currency": "USD",
            "previous": 49.1,
            "estimate": 49.5,
            "actual": 50.3,
            "change": 1.2,
            "impact": "High",
            "changePercentage": 2.4242,
        }
    ]

    with patch.object(service, "_request_json", return_value=payload):
        events = service.fetch_economic_calendar()

    assert len(events) == 1
    assert isinstance(events[0], FMPEconomicEvent)
    assert events[0].country == "US"
    assert events[0].currency == "USD"
    assert events[0].impact == "High"
    assert events[0].change == pytest.approx(1.2)
    assert events[0].change_percentage == pytest.approx(2.4242)


def test_request_json_raises_transient_error_on_http_429() -> None:
    service = FMPService(api_key="test_key")
    http_error = HTTPError(
        url="https://financialmodelingprep.com/stable/quote",
        code=429,
        msg="Too Many Requests",
        hdrs=None,
        fp=io.BytesIO(b'{"error":"rate limit"}'),
    )

    with patch("services.fmp_service.urlopen", side_effect=http_error):
        with pytest.raises(TransientAPIError, match="HTTP 429"):
            service.fetch_latest_price("ABR")


def test_request_json_keeps_401_as_non_transient_service_error() -> None:
    service = FMPService(api_key="test_key")
    http_error = HTTPError(
        url="https://financialmodelingprep.com/stable/quote",
        code=401,
        msg="Unauthorized",
        hdrs=None,
        fp=io.BytesIO(b'{"error":"invalid key"}'),
    )

    with patch("services.fmp_service.urlopen", side_effect=http_error):
        with pytest.raises(FMPServiceError, match="HTTP 401") as exc_info:
            service.fetch_latest_price("ABR")

    assert not isinstance(exc_info.value, TransientAPIError)
