from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from routers import portfolios


def test_build_summary_aggregates_portfolio_metrics() -> None:
    portfolio = SimpleNamespace(
        id=1,
        name="Income Portfolio",
        description="High-yield names",
        created_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
    )
    holdings = [
        portfolios.HoldingSnapshot(
            id=1,
            portfolio_id=1,
            security_id=101,
            symbol="ABRpD",
            company_name="Arbor Realty Trust",
            shares=100.0,
            is_short=False,
            cost_basis_per_share=20.0,
            notes=None,
            added_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
            current_price=22.0,
            current_value=2200.0,
            total_cost=2000.0,
            unrealized_pnl=200.0,
            unrealized_pnl_pct=10.0,
            annual_income=180.0,
            cy=8.0,
            yield_on_cost=9.0,
        ),
        portfolios.HoldingSnapshot(
            id=2,
            portfolio_id=1,
            security_id=102,
            symbol="ABRpE",
            company_name="Arbor Realty Trust",
            shares=50.0,
            is_short=False,
            cost_basis_per_share=18.0,
            notes="Watch call date",
            added_at=datetime(2026, 3, 2, tzinfo=timezone.utc),
            current_price=21.0,
            current_value=1050.0,
            total_cost=900.0,
            unrealized_pnl=150.0,
            unrealized_pnl_pct=16.67,
            annual_income=95.0,
            cy=10.0,
            yield_on_cost=10.56,
        ),
    ]

    summary = portfolios._build_summary(portfolio, holdings)

    assert summary.holding_count == 2
    assert summary.total_value == 3250.0
    assert summary.total_cost == 2900.0
    assert summary.unrealized_pnl == 350.0
    assert summary.unrealized_pnl_pct == 12.07
    assert summary.total_annual_income == 275.0
    assert summary.weighted_avg_cy == 8.65
    assert summary.yield_on_cost == 9.48


def test_build_summary_supports_short_positions() -> None:
    portfolio = SimpleNamespace(
        id=2,
        name="Trader Book",
        description="Long/short",
        created_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
    )
    holdings = [
        portfolios.HoldingSnapshot(
            id=1,
            portfolio_id=2,
            security_id=101,
            symbol="ABRpD",
            company_name="Arbor Realty Trust",
            shares=-100.0,
            is_short=True,
            cost_basis_per_share=20.0,
            notes="short",
            added_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
            current_price=17.0,
            current_value=-1700.0,
            total_cost=-2000.0,
            unrealized_pnl=300.0,
            unrealized_pnl_pct=15.0,
            annual_income=-180.0,
            cy=8.0,
            yield_on_cost=-9.0,
        )
    ]

    summary = portfolios._build_summary(portfolio, holdings)

    assert summary.total_value == -1700.0
    assert summary.total_cost == -2000.0
    assert summary.unrealized_pnl == 300.0
    assert summary.unrealized_pnl_pct == 15.0
    assert summary.total_annual_income == -180.0
    assert summary.weighted_avg_cy == -8.0
    assert summary.yield_on_cost == -9.0


def test_portfolio_filename_slugifies_names() -> None:
    assert portfolios._portfolio_filename(" Income Portfolio ") == "income-portfolio.csv"
    assert portfolios._portfolio_filename("$$$") == "portfolio.csv"


def test_search_securities_returns_sector_and_preserves_order() -> None:
    rows = [
        SimpleNamespace(symbol="ABRpD", company_name="Arbor Realty Trust Series D", sector="MORTGAGE"),
        SimpleNamespace(symbol="ABRpE", company_name="Arbor Realty Trust Series E", sector="MORTGAGE"),
    ]

    class FakeResult:
        def all(self):
            return rows

    class FakeDB:
        async def execute(self, _stmt):
            return FakeResult()

    results = asyncio.run(
        portfolios_search_proxy("abr", FakeDB())
    )

    assert [item.symbol for item in results] == ["ABRpD", "ABRpE"]
    assert results[0].sector == "MORTGAGE"


async def portfolios_search_proxy(query: str, db) -> list:
    from routers.securities import search_securities

    return await search_securities(q=query, limit=10, db=db)


def test_export_portfolio_csv_returns_attachment(monkeypatch) -> None:
    portfolio = SimpleNamespace(id=7, name="Income Portfolio")
    detail = portfolios.PortfolioDetailResponse(
        id=7,
        name="Income Portfolio",
        description=None,
        total_value=3250.0,
        total_cost=2900.0,
        unrealized_pnl=350.0,
        unrealized_pnl_pct=12.07,
        total_annual_income=275.0,
        weighted_avg_cy=8.65,
        yield_on_cost=9.48,
        created_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
        updated_at=datetime(2026, 3, 2, tzinfo=timezone.utc),
        holdings=[
            portfolios.PortfolioHoldingResponse(
                id=1,
                security_id=101,
                symbol="ABRpD",
                company_name="Arbor Realty Trust",
                shares=100.0,
                is_short=False,
                cost_basis_per_share=20.0,
                current_price=22.0,
                current_value=2200.0,
                unrealized_pnl=200.0,
                unrealized_pnl_pct=10.0,
                annual_income=180.0,
                cy=8.0,
                yield_on_cost=9.0,
                notes=None,
                added_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
            )
        ],
        upcoming_dividends=[],
        upcoming_dividend_income_total=0.0,
    )

    async def fake_get_owned_portfolio(_db, _portfolio_id, _user_id):
        return portfolio

    async def fake_build_portfolio_detail(_db, _portfolio):
        return detail

    monkeypatch.setattr(portfolios, "_get_owned_portfolio", fake_get_owned_portfolio)
    monkeypatch.setattr(portfolios, "_build_portfolio_detail", fake_build_portfolio_detail)

    response = asyncio.run(
        portfolios.export_portfolio_csv(
            portfolio_id=7,
            db=None,
            current_user=SimpleNamespace(id=42),
        )
    )

    body = response.body.decode("utf-8")
    assert response.headers["content-disposition"] == 'attachment; filename="income-portfolio.csv"'
    assert "Symbol,Shares,Cost Basis/Share,Current Price,Current Value,P&L,P&L%,Annual Income,Yield on Cost" in body
    assert "ABRpD,100.0000,20.0000,22.0000,2200.00,200.00,10.00,180.00,9.00" in body
