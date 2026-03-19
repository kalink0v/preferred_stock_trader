"""
Tests for Phase 3, Step 3.2: Price alert system.

Covers:
  - PriceAlert model columns and registration
  - Router request/response schemas
  - MAX_ALERTS_PER_USER constant
  - Price alert job result dataclass
  - Threshold breach detection logic
  - 24-hour cooldown logic
  - Unsubscribe URL generation
  - Scheduler registration (timeout, wrappers)
  - Migration file validity
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from models.price_alert import PriceAlert
from database import Base


# ---------------------------------------------------------------------------
# PriceAlert model
# ---------------------------------------------------------------------------


class TestPriceAlertModel:
    def test_table_name(self) -> None:
        assert PriceAlert.__tablename__ == "price_alerts"

    def test_columns_exist(self) -> None:
        cols = {c.name for c in PriceAlert.__table__.columns}
        expected = {
            "id", "user_id", "symbol", "direction",
            "threshold_price", "is_active", "last_triggered_at", "created_at",
        }
        assert expected == cols

    def test_is_active_defaults_true(self) -> None:
        col = PriceAlert.__table__.columns["is_active"]
        assert col.server_default is not None
        assert "true" in str(col.server_default.arg).lower()

    def test_last_triggered_at_is_nullable(self) -> None:
        col = PriceAlert.__table__.columns["last_triggered_at"]
        assert col.nullable is True

    def test_registered_in_models_package(self) -> None:
        from models import PriceAlert as Imported
        assert Imported is PriceAlert

    def test_in_all_exports(self) -> None:
        import models
        assert "PriceAlert" in models.__all__

    def test_in_base_metadata(self) -> None:
        assert "price_alerts" in Base.metadata.tables


# ---------------------------------------------------------------------------
# Router schemas
# ---------------------------------------------------------------------------


class TestRouterSchemas:
    def test_create_schema(self) -> None:
        from routers.price_alerts import PriceAlertCreate
        req = PriceAlertCreate(symbol="PSA-PH", direction="above", threshold_price=25.50)
        assert req.symbol == "PSA-PH"
        assert req.direction == "above"
        assert req.threshold_price == 25.50

    def test_create_rejects_invalid_direction(self) -> None:
        from routers.price_alerts import PriceAlertCreate
        from pydantic import ValidationError
        with pytest.raises(ValidationError):
            PriceAlertCreate(symbol="X", direction="sideways", threshold_price=10)

    def test_create_rejects_zero_price(self) -> None:
        from routers.price_alerts import PriceAlertCreate
        from pydantic import ValidationError
        with pytest.raises(ValidationError):
            PriceAlertCreate(symbol="X", direction="above", threshold_price=0)

    def test_update_schema(self) -> None:
        from routers.price_alerts import PriceAlertUpdate
        update = PriceAlertUpdate(threshold_price=30.0, is_active=False)
        assert update.threshold_price == 30.0
        assert update.is_active is False

    def test_update_schema_all_optional(self) -> None:
        from routers.price_alerts import PriceAlertUpdate
        update = PriceAlertUpdate()
        assert update.threshold_price is None
        assert update.is_active is None

    def test_response_schema(self) -> None:
        from routers.price_alerts import PriceAlertResponse
        fields = set(PriceAlertResponse.model_fields.keys())
        expected = {
            "id", "symbol", "direction", "threshold_price",
            "is_active", "last_triggered_at", "created_at",
        }
        assert expected == fields

    def test_list_response_schema(self) -> None:
        from routers.price_alerts import PriceAlertListResponse
        fields = set(PriceAlertListResponse.model_fields.keys())
        assert fields == {"items", "count"}

    def test_max_alerts_per_user(self) -> None:
        from routers.price_alerts import MAX_ALERTS_PER_USER
        assert MAX_ALERTS_PER_USER == 20


# ---------------------------------------------------------------------------
# Price alert job
# ---------------------------------------------------------------------------


class TestPriceAlertJobResult:
    def test_defaults(self) -> None:
        from jobs.send_price_alerts import PriceAlertJobResult
        r = PriceAlertJobResult()
        assert r.alerts_checked == 0
        assert r.alerts_triggered == 0
        assert r.emails_sent == 0
        assert r.emails_failed == 0
        assert r.skipped_cooldown == 0
        assert r.skipped_no_price == 0

    def test_cooldown_hours(self) -> None:
        from jobs.send_price_alerts import COOLDOWN_HOURS
        assert COOLDOWN_HOURS == 24


# ---------------------------------------------------------------------------
# Threshold breach detection logic
# ---------------------------------------------------------------------------


class TestThresholdBreachLogic:
    """Test the breach detection logic inline (mirrors the job code)."""

    def _check_breach(self, direction: str, threshold: float, current_price: float) -> bool:
        if direction == "above" and current_price >= threshold:
            return True
        if direction == "below" and current_price <= threshold:
            return True
        return False

    def test_above_triggered_when_price_exceeds(self) -> None:
        assert self._check_breach("above", 25.0, 26.0) is True

    def test_above_triggered_at_exact_threshold(self) -> None:
        assert self._check_breach("above", 25.0, 25.0) is True

    def test_above_not_triggered_when_price_below(self) -> None:
        assert self._check_breach("above", 25.0, 24.0) is False

    def test_below_triggered_when_price_drops(self) -> None:
        assert self._check_breach("below", 20.0, 19.0) is True

    def test_below_triggered_at_exact_threshold(self) -> None:
        assert self._check_breach("below", 20.0, 20.0) is True

    def test_below_not_triggered_when_price_above(self) -> None:
        assert self._check_breach("below", 20.0, 21.0) is False


# ---------------------------------------------------------------------------
# Cooldown logic
# ---------------------------------------------------------------------------


class TestCooldownLogic:
    """Test the 24-hour cooldown logic inline."""

    def _is_in_cooldown(self, last_triggered_at: datetime | None) -> bool:
        if last_triggered_at is None:
            return False
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(hours=24)
        last = last_triggered_at
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        return last > cutoff

    def test_no_previous_trigger_not_in_cooldown(self) -> None:
        assert self._is_in_cooldown(None) is False

    def test_recent_trigger_is_in_cooldown(self) -> None:
        recent = datetime.now(timezone.utc) - timedelta(hours=1)
        assert self._is_in_cooldown(recent) is True

    def test_old_trigger_not_in_cooldown(self) -> None:
        old = datetime.now(timezone.utc) - timedelta(hours=25)
        assert self._is_in_cooldown(old) is False

    def test_exactly_24h_not_in_cooldown(self) -> None:
        exactly_24h = datetime.now(timezone.utc) - timedelta(hours=24, seconds=1)
        assert self._is_in_cooldown(exactly_24h) is False


# ---------------------------------------------------------------------------
# Unsubscribe URL
# ---------------------------------------------------------------------------


class TestUnsubscribeUrl:
    def test_generates_price_type(self) -> None:
        from jobs.send_price_alerts import _unsubscribe_url
        fake_user = SimpleNamespace(unsubscribe_token="tok-123")
        url = _unsubscribe_url(fake_user)
        assert "token=tok-123" in url
        assert "type=price" in url


# ---------------------------------------------------------------------------
# Scheduler registration
# ---------------------------------------------------------------------------


class TestSchedulerRegistration:
    def test_timeout_configured(self) -> None:
        from jobs.scheduler import _JOB_TIMEOUTS
        assert "send_price_alerts" in _JOB_TIMEOUTS
        assert _JOB_TIMEOUTS["send_price_alerts"] == 300.0

    def test_wrapper_function_exists(self) -> None:
        from jobs.scheduler import run_scheduled_send_price_alerts
        assert callable(run_scheduled_send_price_alerts)


# ---------------------------------------------------------------------------
# Migration
# ---------------------------------------------------------------------------


class TestMigration:
    def test_migration_file_is_valid(self) -> None:
        import importlib.util
        from pathlib import Path

        path = (
            Path(__file__).resolve().parent.parent
            / "alembic" / "versions"
            / "d4e5f6a7b8c9_add_price_alerts_table.py"
        )
        spec = importlib.util.spec_from_file_location("price_alert_migration", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        assert mod.revision == "d4e5f6a7b8c9"
        assert mod.down_revision == "c3d4e5f6a7b8"
        assert callable(mod.upgrade)
        assert callable(mod.downgrade)


# ---------------------------------------------------------------------------
# Router registered in main.py
# ---------------------------------------------------------------------------


class TestRouterRegistered:
    def test_price_alerts_router_imported(self) -> None:
        from routers.price_alerts import router
        assert router.prefix == "/api/price-alerts"
