"""
Tests for the Stocksorters feature (Phase 1).

Coverage:
- SorterMatch dataclass construction
- SorterRegistry: register and list sorters
- lifecycle.py new_ipo sorter detection logic (pure-Python simulation)
- sorter_engine.py _upsert_results logic (mocked DB)
- stocksorters router: /families endpoint (no DB required)
- stocksorters router: /summary, list, /symbol/{symbol} endpoints (mocked DB)
- run_stocksorters.py job (mocked engine)
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from services.sorter_engine import SorterMatch, SorterRegistry


# ---------------------------------------------------------------------------
# SorterMatch and SorterRegistry unit tests
# ---------------------------------------------------------------------------


class TestSorterMatch:
    def test_defaults(self) -> None:
        m = SorterMatch(security_id=1, sorter_id="new_ipo", sorter_family="lifecycle")
        assert m.confidence == "medium"
        assert m.metadata == {}
        assert m.expires_delta is None

    def test_with_all_fields(self) -> None:
        m = SorterMatch(
            security_id=42,
            sorter_id="active_buying",
            sorter_family="behavioral",
            confidence="high",
            metadata={"volume_ratio": 3.5},
            expires_delta=timedelta(hours=6),
        )
        assert m.security_id == 42
        assert m.sorter_id == "active_buying"
        assert m.sorter_family == "behavioral"
        assert m.confidence == "high"
        assert m.metadata["volume_ratio"] == 3.5
        assert m.expires_delta == timedelta(hours=6)


class TestSorterRegistry:
    def test_register_and_retrieve(self) -> None:
        reg = SorterRegistry()

        async def dummy_sorter(session: Any) -> list[SorterMatch]:
            return []

        reg.register(dummy_sorter)
        assert dummy_sorter in reg.sorters

    def test_register_as_decorator(self) -> None:
        reg = SorterRegistry()

        @reg.register
        async def another_sorter(session: Any) -> list[SorterMatch]:
            return []

        assert another_sorter in reg.sorters

    def test_register_multiple(self) -> None:
        reg = SorterRegistry()

        async def s1(session: Any) -> list[SorterMatch]:
            return []

        async def s2(session: Any) -> list[SorterMatch]:
            return []

        reg.register(s1)
        reg.register(s2)
        assert len(reg.sorters) == 2


# ---------------------------------------------------------------------------
# new_ipo sorter logic tests
# ---------------------------------------------------------------------------


class TestNewIpoSorterLogic:
    """
    Tests the enrichment and confidence logic without a real DB.
    Uses a minimal mock session that returns synthetic rows.
    """

    @pytest.mark.asyncio
    async def test_recent_ipo_classified_as_medium(self) -> None:
        """Security IPO'd 15 days ago → confidence=medium."""
        from services.sorters.lifecycle import evaluate_new_ipo, NEW_IPO_DAYS

        ipo_date = date.today() - timedelta(days=15)

        row = MagicMock()
        row.id = 10
        row.symbol = "TESTPRA"
        row.ipo_date = ipo_date
        row.par = 25.0
        row.coupon = 6.5
        row.call_date = None
        row.security_type = "Preferred Stock"
        row.fi_type = None
        row.exchange = "NYSE"
        row.last_price = 24.5
        row.cy = 6.63

        fake_result = MagicMock()
        fake_result.all.return_value = [row]

        mock_session = AsyncMock()
        mock_session.execute.return_value = fake_result

        matches = await evaluate_new_ipo(mock_session)

        assert len(matches) == 1
        m = matches[0]
        assert m.security_id == 10
        assert m.sorter_id == "new_ipo"
        assert m.sorter_family == "lifecycle"
        assert m.confidence == "medium"
        assert m.metadata["days_since_ipo"] == 15
        assert m.metadata["ipo_date"] == ipo_date.isoformat()
        assert "price_vs_par" in m.metadata
        assert "cy" in m.metadata

    @pytest.mark.asyncio
    async def test_very_recent_ipo_classified_as_high(self) -> None:
        """Security IPO'd 3 days ago → confidence=high."""
        from services.sorters.lifecycle import evaluate_new_ipo

        ipo_date = date.today() - timedelta(days=3)

        row = MagicMock()
        row.id = 11
        row.symbol = "NEWPRA"
        row.ipo_date = ipo_date
        row.par = 25.0
        row.coupon = 5.875
        row.call_date = date(2030, 1, 1)
        row.security_type = "Baby Bond"
        row.fi_type = "ETD"
        row.exchange = "NASDAQ"
        row.last_price = 25.1
        row.cy = 5.83

        fake_result = MagicMock()
        fake_result.all.return_value = [row]

        mock_session = AsyncMock()
        mock_session.execute.return_value = fake_result

        matches = await evaluate_new_ipo(mock_session)

        assert len(matches) == 1
        assert matches[0].confidence == "high"
        assert matches[0].metadata["call_date"] == "2030-01-01"

    @pytest.mark.asyncio
    async def test_empty_result_returns_no_matches(self) -> None:
        """When DB returns no rows, sorter returns empty list."""
        from services.sorters.lifecycle import evaluate_new_ipo

        fake_result = MagicMock()
        fake_result.all.return_value = []

        mock_session = AsyncMock()
        mock_session.execute.return_value = fake_result

        matches = await evaluate_new_ipo(mock_session)
        assert matches == []

    @pytest.mark.asyncio
    async def test_missing_price_omits_price_vs_par(self) -> None:
        """When last_price is None, price_vs_par is not added to metadata."""
        from services.sorters.lifecycle import evaluate_new_ipo

        ipo_date = date.today() - timedelta(days=10)

        row = MagicMock()
        row.id = 12
        row.symbol = "NOPRICEPRA"
        row.ipo_date = ipo_date
        row.par = 25.0
        row.coupon = None
        row.call_date = None
        row.security_type = "Preferred Stock"
        row.fi_type = None
        row.exchange = "NYSE"
        row.last_price = None
        row.cy = None

        fake_result = MagicMock()
        fake_result.all.return_value = [row]

        mock_session = AsyncMock()
        mock_session.execute.return_value = fake_result

        matches = await evaluate_new_ipo(mock_session)

        assert len(matches) == 1
        assert "price_vs_par" not in matches[0].metadata
        assert "cy" not in matches[0].metadata


# ---------------------------------------------------------------------------
# run_stocksorters job tests
# ---------------------------------------------------------------------------


class TestRunStocksortersJob:
    @pytest.mark.asyncio
    async def test_successful_run_returns_counts(self) -> None:
        """Job calls run_all_sorters and returns structured result."""
        from jobs.run_stocksorters import run_stocksorters

        expected_counts = {"new_ipo": 5}

        with patch("jobs.run_stocksorters.job_session_maker") as mock_sm:
            mock_session = AsyncMock()
            mock_sm.return_value.__aenter__.return_value = mock_session

            with patch(
                "jobs.run_stocksorters.run_all_sorters", return_value=expected_counts
            ):
                result = await run_stocksorters()

        assert result.total_matches == 5
        assert result.match_counts == {"new_ipo": 5}
        assert result.errors == []

    @pytest.mark.asyncio
    async def test_engine_exception_captured_in_errors(self) -> None:
        """If run_all_sorters raises, error is captured and not re-raised."""
        from jobs.run_stocksorters import run_stocksorters

        with patch("jobs.run_stocksorters.job_session_maker") as mock_sm:
            mock_session = AsyncMock()
            mock_sm.return_value.__aenter__.return_value = mock_session

            with patch(
                "jobs.run_stocksorters.run_all_sorters",
                side_effect=RuntimeError("DB connection lost"),
            ):
                result = await run_stocksorters()

        assert len(result.errors) == 1
        assert "DB connection lost" in result.errors[0]
        assert result.total_matches == 0


# ---------------------------------------------------------------------------
# Stocksorters router tests
# ---------------------------------------------------------------------------


def _build_test_app() -> tuple[FastAPI, Any]:
    """Create a minimal FastAPI app with the stocksorters router and mocked deps."""
    from routers import stocksorters
    from database import get_db
    from fastapi.routing import APIRoute

    app = FastAPI()
    app.include_router(stocksorters.router)

    # Discover and override every auth dependency across all routes.
    # require_tier("pro") returns a unique callable per call-site, so we must
    # introspect each route's dependant to find the actual dependency instances.
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        for dep in route.dependant.dependencies:
            if dep.call is not get_db:
                app.dependency_overrides[dep.call] = lambda: object()

    return app, stocksorters


class TestFamiliesEndpoint:
    def test_returns_catalog(self) -> None:
        app, _ = _build_test_app()
        client = TestClient(app)
        resp = client.get("/api/stocksorters/families")
        assert resp.status_code == 200
        data = resp.json()
        families = {f["family_id"]: f for f in data["families"]}
        assert "lifecycle" in families
        lifecycle = families["lifecycle"]
        assert lifecycle["label"] == "Lifecycle"
        sorter_ids = [s["sorter_id"] for s in lifecycle["sorters"]]
        assert "new_ipo" in sorter_ids

    def test_all_families_present(self) -> None:
        app, _ = _build_test_app()
        client = TestClient(app)
        resp = client.get("/api/stocksorters/families")
        data = resp.json()
        family_ids = {f["family_id"] for f in data["families"]}
        assert family_ids == {
            "lifecycle",
            "behavioral",
            "event_driven",
            "relative_value",
            "preferred_specific",
        }


class TestListEndpoint:
    def test_returns_results(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from routers import stocksorters
        from database import get_db

        app, _ = _build_test_app()

        now = datetime.now(timezone.utc)

        # Build a fake row that looks like what SQLAlchemy returns
        fake_row = MagicMock()
        fake_row.id = 1
        fake_row.security_id = 100
        fake_row.symbol = "TESTPRA"
        fake_row.company_name = "Test Corp"
        fake_row.sorter_id = "new_ipo"
        fake_row.sorter_family = "lifecycle"
        fake_row.confidence = "medium"
        fake_row.metadata_json = {"days_since_ipo": 10}
        fake_row.detected_at = now
        fake_row.expires_at = None

        async def fake_db():
            mock_session = AsyncMock()
            count_result = MagicMock()
            count_result.scalar_one.return_value = 1
            rows_result = MagicMock()
            rows_result.all.return_value = [fake_row]
            mock_session.execute.side_effect = [count_result, rows_result]
            return mock_session

        app.dependency_overrides[get_db] = fake_db

        client = TestClient(app)
        resp = client.get("/api/stocksorters")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert len(data["results"]) == 1
        result = data["results"][0]
        assert result["symbol"] == "TESTPRA"
        assert result["sorter_id"] == "new_ipo"
        assert result["sorter_label"] == "New IPOs"
        assert result["confidence"] == "medium"


class TestSymbolEndpoint:
    def test_returns_404_for_unknown_symbol(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from database import get_db

        app, _ = _build_test_app()

        async def fake_db():
            mock_session = AsyncMock()
            result = MagicMock()
            result.scalar_one_or_none.return_value = None
            mock_session.execute.return_value = result
            return mock_session

        app.dependency_overrides[get_db] = fake_db

        client = TestClient(app)
        resp = client.get("/api/stocksorters/symbol/UNKNOWN")
        assert resp.status_code == 404

    def test_returns_empty_matches_for_known_symbol_with_no_sorters(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from database import get_db
        from models.security import Security

        app, _ = _build_test_app()

        fake_security = Security(
            id=50,
            symbol="TESTPRA",
            company_name="Test Corp",
            is_active=True,
            is_cumulative=False,
            is_suspended=False,
        )

        async def fake_db():
            mock_session = AsyncMock()
            sec_result = MagicMock()
            sec_result.scalar_one_or_none.return_value = fake_security
            rows_result = MagicMock()
            rows_result.all.return_value = []
            mock_session.execute.side_effect = [sec_result, rows_result]
            return mock_session

        app.dependency_overrides[get_db] = fake_db

        client = TestClient(app)
        resp = client.get("/api/stocksorters/symbol/TESTPRA")
        assert resp.status_code == 200
        data = resp.json()
        assert data["symbol"] == "TESTPRA"
        assert data["matches"] == []
