from __future__ import annotations

import io
import json
from datetime import date
from urllib.error import URLError
from unittest.mock import patch

import pytest

from config import settings
from services.fred_service import FredService, FredServiceError, TransientAPIError


class _FakeHTTPResponse(io.BytesIO):
    def __init__(self, payload: dict, status: int = 200):
        super().__init__(json.dumps(payload).encode("utf-8"))
        self.status = status

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.close()
        return False


def test_fetch_latest_sofr_success() -> None:
    payload = {
        "observations": [
            {
                "date": "2026-03-02",
                "value": "4.31",
            }
        ]
    }
    service = FredService(api_key="test_key")

    with patch("services.fred_service.urlopen", return_value=_FakeHTTPResponse(payload)):
        result = service.fetch_latest_sofr()

    assert result.benchmark_type == "SOFR"
    assert result.series_id == "SOFR"
    assert result.rate_date == date(2026, 3, 2)
    assert result.rate_value == pytest.approx(4.31)
    assert result.source == "fred"


def test_fetch_latest_treasury_5y_success() -> None:
    payload = {
        "observations": [
            {
                "date": "2026-03-02",
                "value": "3.95",
            }
        ]
    }
    service = FredService(api_key="test_key")

    with patch("services.fred_service.urlopen", return_value=_FakeHTTPResponse(payload)):
        result = service.fetch_latest_treasury_5y()

    assert result.benchmark_type == "TY5Y"
    assert result.series_id == "DGS5"
    assert result.rate_date == date(2026, 3, 2)
    assert result.rate_value == pytest.approx(3.95)


def test_fetch_latest_treasury_10y_success() -> None:
    payload = {
        "observations": [
            {
                "date": "2026-03-02",
                "value": "4.15",
            }
        ]
    }
    service = FredService(api_key="test_key")

    with patch("services.fred_service.urlopen", return_value=_FakeHTTPResponse(payload)):
        result = service.fetch_latest_treasury_10y()

    assert result.benchmark_type == "TY10Y"
    assert result.series_id == "DGS10"
    assert result.rate_date == date(2026, 3, 2)
    assert result.rate_value == pytest.approx(4.15)


def test_init_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "fred_api_key", "", raising=False)
    with pytest.raises(FredServiceError, match="FRED API key is missing"):
        FredService()


def test_fetch_raises_when_no_observations() -> None:
    payload = {"observations": []}
    service = FredService(api_key="test_key")

    with patch("services.fred_service.urlopen", return_value=_FakeHTTPResponse(payload)):
        with pytest.raises(FredServiceError, match="No observations"):
            service.fetch_latest_sofr()


def test_fetch_raises_when_latest_value_is_missing() -> None:
    payload = {
        "observations": [
            {
                "date": "2026-03-02",
                "value": ".",
            }
        ]
    }
    service = FredService(api_key="test_key")

    with patch("services.fred_service.urlopen", return_value=_FakeHTTPResponse(payload)):
        with pytest.raises(FredServiceError, match="No recent numeric observations"):
            service.fetch_latest_sofr()


def test_fetch_skips_missing_and_uses_next_numeric_observation() -> None:
    payload = {
        "observations": [
            {
                "date": "2026-03-03",
                "value": ".",
            },
            {
                "date": "2026-03-02",
                "value": "4.31",
            },
        ]
    }
    service = FredService(api_key="test_key")

    with patch("services.fred_service.urlopen", return_value=_FakeHTTPResponse(payload)):
        result = service.fetch_latest_sofr()

    assert result.rate_date == date(2026, 3, 2)
    assert result.rate_value == pytest.approx(4.31)


def test_fetch_raises_on_http_error_status() -> None:
    payload = {"observations": [{"date": "2026-03-02", "value": "4.31"}]}
    service = FredService(api_key="test_key")

    with patch("services.fred_service.urlopen", return_value=_FakeHTTPResponse(payload, status=500)):
        with pytest.raises(FredServiceError, match="HTTP status 500"):
            service.fetch_latest_sofr()


def test_fetch_raises_on_network_error() -> None:
    service = FredService(api_key="test_key")

    with patch("services.fred_service.urlopen", side_effect=URLError("network down")):
        with pytest.raises(FredServiceError, match="Unable to reach FRED"):
            service.fetch_latest_sofr()


def test_fetch_raises_transient_error_on_timeout() -> None:
    service = FredService(api_key="test_key")

    with patch("services.fred_service.urlopen", side_effect=TimeoutError("timed out")):
        with pytest.raises(TransientAPIError, match="timed out"):
            service.fetch_latest_sofr()

