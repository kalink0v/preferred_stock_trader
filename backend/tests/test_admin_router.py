from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from models.security import Security
from routers.admin import (
    AdminSecurityResponse,
    CircuitBreakerStatus,
    DataSourceFreshness,
    DataQualityResponse,
    JobHealthStatus,
    SchedulerHealthResponse,
    _count_fallback_log_entries,
    _determine_scheduler_health_status,
    _normalize_security_fields,
    _parse_csv_date,
    _ensure_admin_user,
    _top_security_summaries,
)


def test_normalize_security_fields_trims_symbol_and_upcases_other_identifiers():
    payload = _normalize_security_fields(
        {
            "symbol": " NEEpV ",
            "company_name": " Arbor Realty Trust ",
            "common_stock_symbol": " abr ",
            "cusip": " 038923108 ",
            "exchange": " nyse ",
        }
    )

    assert payload["symbol"] == "NEEpV"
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
    assert "jobs" in SchedulerHealthResponse.model_fields
    assert "data_freshness" in SchedulerHealthResponse.model_fields
    assert "circuit_breakers" in SchedulerHealthResponse.model_fields
    assert "timeout_seconds" in JobHealthStatus.model_fields
    assert "fallback_log_entries" in SchedulerHealthResponse.model_fields


def test_ensure_admin_user_accepts_admin_accounts():
    user = SimpleNamespace(is_admin=True)
    assert _ensure_admin_user(user) is user


def test_ensure_admin_user_rejects_non_admin_accounts():
    user = SimpleNamespace(is_admin=False)
    with pytest.raises(Exception, match="Admin access required"):
        _ensure_admin_user(user)


def test_scheduler_health_status_becomes_unhealthy_for_open_circuit():
    status = _determine_scheduler_health_status(
        jobs=[
            JobHealthStatus(
                job_id="fetch_prices_market_hours",
                last_run_time=None,
                last_status="ok",
                last_duration_ms=None,
                next_scheduled_run=None,
                consecutive_failures=0,
                is_paused=False,
                timeout_seconds=300.0,
            )
        ],
        data_freshness=[
            DataSourceFreshness(
                source="prices",
                is_fresh=True,
                last_updated=None,
                threshold="30 min",
                staleness_seconds=None,
                details="ok",
            )
        ],
        circuit_breakers=[
            CircuitBreakerStatus(
                name="invesco_scraper",
                state="open",
                consecutive_failures=3,
                last_failure_time=None,
            )
        ],
    )
    assert status == "unhealthy"


def test_count_fallback_log_entries_reads_jsonl(tmp_path: Path):
    fallback_dir = tmp_path / "backend" / "logs"
    fallback_dir.mkdir(parents=True, exist_ok=True)
    fallback_path = fallback_dir / "job_log_fallback.jsonl"
    fallback_path.write_text('{"job_name":"a"}\n{"job_name":"b"}\n', encoding="utf-8")
    assert _count_fallback_log_entries(fallback_path) == 2
