from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from services.fmp_service import (
    FMPBatchPriceFetchResult,
    FMPCompanyProfile,
    FMPDividend,
    FMPETFHolding,
    FMPNewsArticle,
    FMPPriceQuote,
    FMPService,
    FMPServiceError,
)


def test_init_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FMP_API_KEY", raising=False)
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
    service = FMPService(api_key="test_key")
    seen_params: list[dict[str, str]] = []

    def _fake_request(path: str, params: dict[str, str]) -> list[dict[str, object]]:
        seen_params.append(params)
        return [{"symbol": "ABR-PD", "price": 17.5}]

    with patch.object(service, "_request_json", side_effect=_fake_request):
        quote = service.fetch_latest_price("ABRpD")

    assert quote.fmp_symbol == "ABR-PD"
    assert seen_params
    assert seen_params[0]["symbol"] == "ABR-PD"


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
