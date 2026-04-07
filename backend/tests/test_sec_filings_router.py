from __future__ import annotations

from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
import pytest

from models.sec_filing_classification import SecFilingClassification
from routers import sec_filings
from services.sec_filings_feed import ImpactFeedRecord


def _create_app() -> FastAPI:
    app = FastAPI()
    app.include_router(sec_filings.router)
    app.dependency_overrides[sec_filings.get_db] = lambda: object()

    route = next(
        route
        for route in app.routes
        if isinstance(route, APIRoute) and route.path == "/api/sec-filings/impact-feed"
    )
    auth_dependency = next(
        dependency.call
        for dependency in route.dependant.dependencies
        if dependency.call is not sec_filings.get_db
    )
    app.dependency_overrides[auth_dependency] = lambda: object()
    return app


def test_impact_feed_returns_db_backed_filings(monkeypatch: pytest.MonkeyPatch) -> None:
    filing = SecFilingClassification(
        id=42,
        symbol="ABR",
        filing_url="https://www.sec.gov/Archives/test.htm",
        form_type="8-K",
        filing_date="2026-03-18",
        impact_level="high",
        impact_category="dividend_suspension",
        impact_reason="Preferred dividend suspended pending board review.",
        affected_preferred_tickers=["ABR-D"],
        expected_price_move="-5-15%",
        matched_8k_items=["8.01"],
        classified_by="content_rule",
    )

    async def _fake_fetch_impact_feed(*, db, limit: int, offset: int):
        assert limit == 10
        assert offset == 5
        assert db is not None
        return 1, [ImpactFeedRecord(filing=filing, company_name="Arbor Realty Trust")]

    monkeypatch.setattr(sec_filings, "fetch_impact_feed", _fake_fetch_impact_feed)

    client = TestClient(_create_app())
    response = client.get("/api/sec-filings/impact-feed?limit=10&offset=5")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "max-age=60, stale-while-revalidate=30"
    assert response.json() == {
        "total": 1,
        "limit": 10,
        "offset": 5,
        "filings": [
            {
                "classification_id": 42,
                "symbol": "ABR",
                "company_name": "Arbor Realty Trust",
                "filing_type": "8-K",
                "title": "8-K: Dividend Suspension",
                "summary": "Preferred dividend suspended pending board review.",
                "filing_date": "2026-03-18",
                "impact": "high",
                "impact_level": "high",
                "impact_category": "dividend_suspension",
                "impact_reason": "Preferred dividend suspended pending board review.",
                "edgar_url": "https://www.sec.gov/Archives/test.htm",
                "affected_preferred_tickers": ["ABR-D"],
                "expected_price_move": "-5-15%",
                "matched_8k_items": ["8.01"],
                "classified_by": "content_rule",
            }
        ],
    }


def test_impact_feed_title_falls_back_to_form_type(monkeypatch: pytest.MonkeyPatch) -> None:
    filing = SecFilingClassification(
        id=7,
        symbol="XYZ",
        filing_url="https://www.sec.gov/Archives/xyz.htm",
        form_type="10-Q",
        filing_date="2026-03-01",
        impact_level="medium",
        impact_category=None,
        impact_reason=None,
        affected_preferred_tickers=[],
        expected_price_move="unknown",
        matched_8k_items=[],
        classified_by="keyword_only",
    )

    async def _fake_fetch_impact_feed(*, db, limit: int, offset: int):
        return 1, [ImpactFeedRecord(filing=filing, company_name=None)]

    monkeypatch.setattr(sec_filings, "fetch_impact_feed", _fake_fetch_impact_feed)

    client = TestClient(_create_app())
    response = client.get("/api/sec-filings/impact-feed")

    assert response.status_code == 200
    payload = response.json()
    assert payload["filings"][0]["classification_id"] == 7
    assert payload["filings"][0]["title"] == "10-Q"
    assert payload["filings"][0]["impact"] == "medium"
