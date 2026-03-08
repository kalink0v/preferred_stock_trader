from datetime import date
from types import SimpleNamespace

import pytest

from models.security import Security
from routers.admin import (
    AdminSecurityResponse,
    DataQualityResponse,
    _normalize_security_fields,
    _parse_csv_date,
    _ensure_admin_user,
    _top_security_summaries,
)


def test_normalize_security_fields_trims_and_upcases_identifiers():
    payload = _normalize_security_fields(
        {
            "symbol": " abrpd ",
            "company_name": " Arbor Realty Trust ",
            "common_stock_symbol": " abr ",
            "cusip": " 038923108 ",
            "exchange": " nyse ",
        }
    )

    assert payload["symbol"] == "ABRPD"
    assert payload["company_name"] == "Arbor Realty Trust"
    assert payload["common_stock_symbol"] == "ABR"
    assert payload["cusip"] == "038923108"
    assert payload["exchange"] == "nyse"


def test_parse_csv_date_accepts_iso_dates():
    assert _parse_csv_date("2025-06-01", 2, "sp_date") == date(2025, 6, 1)


def test_parse_csv_date_rejects_invalid_values():
    with pytest.raises(ValueError, match="Row 5: invalid sp_date '06/01/2025'"):
        _parse_csv_date("06/01/2025", 5, "sp_date")


def test_top_security_summaries_sorts_and_limits():
    items = [
        Security(id=1, symbol="ZZZ", company_name="Zulu Co"),
        Security(id=2, symbol="AAA", company_name="Alpha Co"),
        Security(id=3, symbol="MMM", company_name="Mike Co"),
    ]

    summaries = _top_security_summaries(items, limit=2)

    assert [item.symbol for item in summaries] == ["AAA", "MMM"]


def test_admin_response_and_data_quality_models_include_new_fields():
    assert "symbol" in AdminSecurityResponse.model_fields
    assert "missing_prices_details" in DataQualityResponse.model_fields
    assert "stale_calculations_details" in DataQualityResponse.model_fields


def test_ensure_admin_user_accepts_admin_accounts():
    user = SimpleNamespace(is_admin=True)
    assert _ensure_admin_user(user) is user


def test_ensure_admin_user_rejects_non_admin_accounts():
    user = SimpleNamespace(is_admin=False)
    with pytest.raises(Exception, match="Admin access required"):
        _ensure_admin_user(user)
