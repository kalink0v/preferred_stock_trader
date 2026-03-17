"""
Portfolio API router.

Milestone 32: per-user portfolio tracking with holdings CRUD, summary metrics,
upcoming dividends, and CSV export.
"""

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_current_user, require_tier
from database import get_db
from models.calculated_metric import CalculatedMetric
from models.dividend import Dividend
from models.portfolio import Portfolio
from models.portfolio_holding import PortfolioHolding
from models.price import Price
from models.security import Security
from models.user import User

router = APIRouter(prefix="/api/portfolios", tags=["portfolios"])


def _to_float(value: Decimal | float | int | None) -> float | None:
    """Convert Decimal-like DB values to JSON-friendly floats."""
    if value is None:
        return None
    return float(value)


def _clean_optional_text(value: str | None) -> str | None:
    """Normalize empty strings to None for optional text fields."""
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _portfolio_filename(name: str) -> str:
    """Create a safe CSV filename from the portfolio name."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", name.strip().lower()).strip("-")
    return f"{slug or 'portfolio'}.csv"


def _frequency_label(freq: int | None) -> str | None:
    """Map frequency integers to the shared UI labels used elsewhere."""
    if freq is None:
        return None
    return {1: "Annual", 2: "Semi-Annual", 4: "Quarterly", 12: "Monthly"}.get(freq, str(freq))


@dataclass(slots=True)
class HoldingSnapshot:
    """Internal enriched holding representation used for API responses."""

    id: int
    portfolio_id: int
    security_id: int
    symbol: str
    company_name: str
    shares: float
    is_short: bool
    cost_basis_per_share: float | None
    notes: str | None
    added_at: datetime
    current_price: float | None
    current_value: float | None
    total_cost: float | None
    unrealized_pnl: float | None
    unrealized_pnl_pct: float | None
    annual_income: float | None
    cy: float | None
    yield_on_cost: float | None


class PortfolioSummaryResponse(BaseModel):
    id: int
    name: str
    description: str | None = None
    holding_count: int
    total_value: float
    total_cost: float
    unrealized_pnl: float
    unrealized_pnl_pct: float | None = None
    total_annual_income: float
    weighted_avg_cy: float | None = None
    yield_on_cost: float | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PortfolioCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class PortfolioCreateResponse(BaseModel):
    id: int
    name: str
    description: str | None = None
    created_at: datetime


class PortfolioHoldingResponse(BaseModel):
    id: int
    security_id: int
    symbol: str
    company_name: str
    shares: float
    is_short: bool
    cost_basis_per_share: float | None = None
    current_price: float | None = None
    current_value: float | None = None
    unrealized_pnl: float | None = None
    unrealized_pnl_pct: float | None = None
    annual_income: float | None = None
    cy: float | None = None
    yield_on_cost: float | None = None
    notes: str | None = None
    added_at: datetime


class UpcomingDividendResponse(BaseModel):
    symbol: str
    ex_date: date
    days_to_ex_dividend: int
    payment_date: date | None = None
    frequency: str | None = None
    amount_per_share: float
    shares: float
    total_income: float
    is_short: bool


class PortfolioDetailResponse(BaseModel):
    id: int
    name: str
    description: str | None = None
    total_value: float
    total_cost: float
    unrealized_pnl: float
    unrealized_pnl_pct: float | None = None
    total_annual_income: float
    weighted_avg_cy: float | None = None
    yield_on_cost: float | None = None
    created_at: datetime
    updated_at: datetime
    holdings: list[PortfolioHoldingResponse]
    upcoming_dividends: list[UpcomingDividendResponse]
    upcoming_dividend_income_total: float


class HoldingCreateRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=20)
    shares: float
    cost_basis_per_share: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("shares")
    @classmethod
    def validate_shares(cls, value: float) -> float:
        if value == 0:
            raise ValueError("Shares must be greater than 0 for long positions or less than 0 for short positions.")
        return value


class HoldingUpdateRequest(BaseModel):
    shares: float
    cost_basis_per_share: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("shares")
    @classmethod
    def validate_shares(cls, value: float) -> float:
        if value == 0:
            raise ValueError("Shares must be greater than 0 for long positions or less than 0 for short positions.")
        return value


async def _get_owned_portfolio(
    db: AsyncSession,
    portfolio_id: int,
    user_id: int,
) -> Portfolio:
    """Load a portfolio only if it belongs to the authenticated user."""
    result = await db.execute(
        select(Portfolio).where(
            Portfolio.id == portfolio_id,
            Portfolio.user_id == user_id,
        )
    )
    portfolio = result.scalar_one_or_none()
    if portfolio is None:
        raise HTTPException(status_code=404, detail="Portfolio not found.")
    return portfolio


async def _get_portfolio_holding(
    db: AsyncSession,
    portfolio_id: int,
    holding_id: int,
) -> PortfolioHolding:
    """Load a holding row by id scoped to a portfolio."""
    result = await db.execute(
        select(PortfolioHolding).where(
            PortfolioHolding.id == holding_id,
            PortfolioHolding.portfolio_id == portfolio_id,
        )
    )
    holding = result.scalar_one_or_none()
    if holding is None:
        raise HTTPException(status_code=404, detail="Portfolio holding not found.")
    return holding


async def _fetch_holding_snapshots(
    db: AsyncSession,
    portfolio_ids: list[int],
) -> dict[int, list[HoldingSnapshot]]:
    """Fetch all enriched holding rows for one or more portfolios."""
    if not portfolio_ids:
        return {}

    result = await db.execute(
        select(
            PortfolioHolding.id,
            PortfolioHolding.portfolio_id,
            PortfolioHolding.security_id,
            PortfolioHolding.shares,
            PortfolioHolding.cost_basis_per_share,
            PortfolioHolding.notes,
            PortfolioHolding.added_at,
            Security.symbol,
            Security.company_name,
            Security.annual_amount,
            Price.last,
            CalculatedMetric.cy,
            CalculatedMetric.current_annual_amount,
        )
        .select_from(PortfolioHolding)
        .join(Security, Security.id == PortfolioHolding.security_id)
        .outerjoin(Price, Price.security_id == PortfolioHolding.security_id)
        .outerjoin(CalculatedMetric, CalculatedMetric.security_id == PortfolioHolding.security_id)
        .where(PortfolioHolding.portfolio_id.in_(portfolio_ids))
        .order_by(Security.symbol.asc(), PortfolioHolding.id.asc())
    )

    grouped: dict[int, list[HoldingSnapshot]] = defaultdict(list)
    for row in result.all():
        shares = _to_float(row.shares) or 0.0
        is_short = shares < 0
        cost_basis = _to_float(row.cost_basis_per_share)
        current_price = _to_float(row.last)
        annual_amount = _to_float(row.current_annual_amount)
        if annual_amount is None:
            annual_amount = _to_float(row.annual_amount)

        total_cost = shares * cost_basis if cost_basis is not None else None
        current_value = shares * current_price if current_price is not None else None
        unrealized_pnl = (
            current_value - total_cost
            if current_value is not None and total_cost is not None
            else None
        )
        unrealized_pnl_pct = (
            (unrealized_pnl / abs(total_cost)) * 100.0
            if unrealized_pnl is not None and total_cost not in (None, 0)
            else None
        )
        annual_income = shares * annual_amount if annual_amount is not None else None
        yield_on_cost = (
            (annual_income / abs(total_cost)) * 100.0
            if annual_income is not None and total_cost not in (None, 0)
            else None
        )

        grouped[row.portfolio_id].append(
            HoldingSnapshot(
                id=row.id,
                portfolio_id=row.portfolio_id,
                security_id=row.security_id,
                symbol=row.symbol,
                company_name=row.company_name,
                shares=shares,
                is_short=is_short,
                cost_basis_per_share=cost_basis,
                notes=row.notes,
                added_at=row.added_at,
                current_price=current_price,
                current_value=current_value,
                total_cost=total_cost,
                unrealized_pnl=unrealized_pnl,
                unrealized_pnl_pct=unrealized_pnl_pct,
                annual_income=annual_income,
                cy=_to_float(row.cy),
                yield_on_cost=yield_on_cost,
            )
        )

    return grouped


def _build_summary(
    portfolio: Portfolio,
    holdings: list[HoldingSnapshot],
) -> PortfolioSummaryResponse:
    """Aggregate per-portfolio totals from holding snapshots."""
    total_value = round(sum(h.current_value or 0.0 for h in holdings), 2)
    total_cost = round(sum(h.total_cost or 0.0 for h in holdings), 2)
    total_annual_income = round(sum(h.annual_income or 0.0 for h in holdings), 2)
    unrealized_pnl = round(sum(h.unrealized_pnl or 0.0 for h in holdings), 2)
    gross_cost_basis = sum(abs(h.total_cost) for h in holdings if h.total_cost is not None)
    unrealized_pnl_pct = (
        round((unrealized_pnl / gross_cost_basis) * 100.0, 2) if gross_cost_basis > 0 else None
    )

    weighted_value = sum(
        (h.current_value or 0.0) * (h.cy or 0.0)
        for h in holdings
        if h.current_value is not None and h.cy is not None
    )
    weight_base = sum(
        abs(h.current_value) for h in holdings if h.current_value is not None and h.cy is not None
    )
    weighted_avg_cy = round(weighted_value / weight_base, 2) if weight_base > 0 else None
    yield_on_cost = round((total_annual_income / gross_cost_basis) * 100.0, 2) if gross_cost_basis > 0 else None

    return PortfolioSummaryResponse(
        id=portfolio.id,
        name=portfolio.name,
        description=portfolio.description,
        holding_count=len(holdings),
        total_value=total_value,
        total_cost=total_cost,
        unrealized_pnl=unrealized_pnl,
        unrealized_pnl_pct=unrealized_pnl_pct,
        total_annual_income=total_annual_income,
        weighted_avg_cy=weighted_avg_cy,
        yield_on_cost=yield_on_cost,
        created_at=portfolio.created_at,
    )


def _serialize_holding(holding: HoldingSnapshot) -> PortfolioHoldingResponse:
    """Convert an internal holding snapshot to an API response."""
    return PortfolioHoldingResponse(
        id=holding.id,
        security_id=holding.security_id,
        symbol=holding.symbol,
        company_name=holding.company_name,
        shares=round(holding.shares, 4),
        is_short=holding.is_short,
        cost_basis_per_share=(
            round(holding.cost_basis_per_share, 4)
            if holding.cost_basis_per_share is not None
            else None
        ),
        current_price=round(holding.current_price, 4) if holding.current_price is not None else None,
        current_value=round(holding.current_value, 2) if holding.current_value is not None else None,
        unrealized_pnl=round(holding.unrealized_pnl, 2) if holding.unrealized_pnl is not None else None,
        unrealized_pnl_pct=(
            round(holding.unrealized_pnl_pct, 2)
            if holding.unrealized_pnl_pct is not None
            else None
        ),
        annual_income=round(holding.annual_income, 2) if holding.annual_income is not None else None,
        cy=round(holding.cy, 2) if holding.cy is not None else None,
        yield_on_cost=round(holding.yield_on_cost, 2) if holding.yield_on_cost is not None else None,
        notes=holding.notes,
        added_at=holding.added_at,
    )


async def _fetch_upcoming_dividends(
    db: AsyncSession,
    portfolio_id: int,
    days_ahead: int = 30,
) -> tuple[list[UpcomingDividendResponse], float]:
    """Return dividend events for all holdings in the next N days."""
    today = date.today()
    end_date = today + timedelta(days=days_ahead)

    result = await db.execute(
        select(
            Security.symbol,
            Dividend.ex_date,
            Dividend.payment_date,
            Dividend.frequency,
            Dividend.amount,
            PortfolioHolding.shares,
        )
        .select_from(PortfolioHolding)
        .join(Security, Security.id == PortfolioHolding.security_id)
        .join(Dividend, Dividend.security_id == PortfolioHolding.security_id)
        .where(
            PortfolioHolding.portfolio_id == portfolio_id,
            Dividend.ex_date >= today,
            Dividend.ex_date <= end_date,
            Dividend.is_suspended.is_(False),
            Dividend.amount.is_not(None),
        )
        .order_by(Dividend.ex_date.asc(), Security.symbol.asc())
    )

    items: list[UpcomingDividendResponse] = []
    total_income = 0.0
    for row in result.all():
        amount_per_share = _to_float(row.amount) or 0.0
        shares = _to_float(row.shares) or 0.0
        is_short = shares < 0
        total_income = total_income + (amount_per_share * shares)
        items.append(
            UpcomingDividendResponse(
                symbol=row.symbol,
                ex_date=row.ex_date,
                days_to_ex_dividend=(row.ex_date - today).days,
                payment_date=row.payment_date,
                frequency=_frequency_label(row.frequency),
                amount_per_share=round(amount_per_share, 6),
                shares=round(shares, 4),
                total_income=round(amount_per_share * shares, 2),
                is_short=is_short,
            )
        )

    return items, round(total_income, 2)


async def _build_portfolio_detail(
    db: AsyncSession,
    portfolio: Portfolio,
) -> PortfolioDetailResponse:
    """Build the full portfolio response including holdings and upcoming dividends."""
    holdings_map = await _fetch_holding_snapshots(db, [portfolio.id])
    holdings = holdings_map.get(portfolio.id, [])
    summary = _build_summary(portfolio, holdings)
    upcoming_dividends, upcoming_total = await _fetch_upcoming_dividends(db, portfolio.id)

    return PortfolioDetailResponse(
        id=portfolio.id,
        name=portfolio.name,
        description=portfolio.description,
        total_value=summary.total_value,
        total_cost=summary.total_cost,
        unrealized_pnl=summary.unrealized_pnl,
        unrealized_pnl_pct=summary.unrealized_pnl_pct,
        total_annual_income=summary.total_annual_income,
        weighted_avg_cy=summary.weighted_avg_cy,
        yield_on_cost=summary.yield_on_cost,
        created_at=portfolio.created_at,
        updated_at=portfolio.updated_at,
        holdings=[_serialize_holding(holding) for holding in holdings],
        upcoming_dividends=upcoming_dividends,
        upcoming_dividend_income_total=upcoming_total,
    )


@router.get("", response_model=list[PortfolioSummaryResponse])
async def list_portfolios(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_tier("pro")),
) -> list[PortfolioSummaryResponse]:
    """List portfolio cards for the authenticated user."""
    result = await db.execute(
        select(Portfolio)
        .where(Portfolio.user_id == current_user.id)
        .order_by(Portfolio.created_at.desc(), Portfolio.id.desc())
    )
    portfolios = result.scalars().all()
    if not portfolios:
        return []

    holdings_map = await _fetch_holding_snapshots(db, [portfolio.id for portfolio in portfolios])
    return [
        _build_summary(portfolio, holdings_map.get(portfolio.id, []))
        for portfolio in portfolios
    ]


@router.post("", response_model=PortfolioCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_portfolio(
    payload: PortfolioCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_tier("pro")),
) -> PortfolioCreateResponse:
    """Create a new portfolio for the current user."""
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Portfolio name is required.")

    portfolio = Portfolio(
        user_id=current_user.id,
        name=name,
        description=_clean_optional_text(payload.description),
    )
    db.add(portfolio)
    await db.flush()

    return PortfolioCreateResponse(
        id=portfolio.id,
        name=portfolio.name,
        description=portfolio.description,
        created_at=portfolio.created_at,
    )


@router.get("/{portfolio_id}", response_model=PortfolioDetailResponse)
async def get_portfolio(
    portfolio_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_tier("pro")),
) -> PortfolioDetailResponse:
    """Get detail for one owned portfolio."""
    portfolio = await _get_owned_portfolio(db, portfolio_id, current_user.id)
    return await _build_portfolio_detail(db, portfolio)


@router.post("/{portfolio_id}/holdings", response_model=PortfolioHoldingResponse, status_code=status.HTTP_201_CREATED)
async def add_portfolio_holding(
    portfolio_id: int,
    payload: HoldingCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_tier("pro")),
) -> PortfolioHoldingResponse:
    """Add a new holding to an owned portfolio."""
    portfolio = await _get_owned_portfolio(db, portfolio_id, current_user.id)
    symbol = payload.symbol.strip().upper()

    security_result = await db.execute(
        select(Security).where(func.lower(Security.symbol) == symbol.lower())
    )
    security = security_result.scalar_one_or_none()
    if security is None:
        raise HTTPException(status_code=404, detail=f"Security '{symbol}' not found.")

    duplicate_result = await db.execute(
        select(PortfolioHolding.id).where(
            PortfolioHolding.portfolio_id == portfolio.id,
            PortfolioHolding.security_id == security.id,
        )
    )
    if duplicate_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=400,
            detail=f"{symbol} is already in this portfolio. Edit the existing position instead.",
        )

    holding = PortfolioHolding(
        portfolio_id=portfolio.id,
        security_id=security.id,
        shares=payload.shares,
        cost_basis_per_share=payload.cost_basis_per_share,
        notes=_clean_optional_text(payload.notes),
    )
    db.add(holding)
    await db.flush()

    holdings_map = await _fetch_holding_snapshots(db, [portfolio.id])
    created = next((item for item in holdings_map.get(portfolio.id, []) if item.id == holding.id), None)
    if created is None:
        raise HTTPException(status_code=500, detail="Failed to load created holding.")
    return _serialize_holding(created)


@router.put("/{portfolio_id}/holdings/{holding_id}", response_model=PortfolioHoldingResponse)
async def update_portfolio_holding(
    portfolio_id: int,
    holding_id: int,
    payload: HoldingUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_tier("pro")),
) -> PortfolioHoldingResponse:
    """Update shares, cost basis, or notes for an existing holding."""
    portfolio = await _get_owned_portfolio(db, portfolio_id, current_user.id)
    holding = await _get_portfolio_holding(db, portfolio.id, holding_id)

    holding.shares = payload.shares
    holding.cost_basis_per_share = payload.cost_basis_per_share
    holding.notes = _clean_optional_text(payload.notes)
    await db.flush()

    holdings_map = await _fetch_holding_snapshots(db, [portfolio.id])
    updated = next((item for item in holdings_map.get(portfolio.id, []) if item.id == holding.id), None)
    if updated is None:
        raise HTTPException(status_code=500, detail="Failed to load updated holding.")
    return _serialize_holding(updated)


@router.delete("/{portfolio_id}/holdings/{holding_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_portfolio_holding(
    portfolio_id: int,
    holding_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_tier("pro")),
) -> Response:
    """Remove a holding from an owned portfolio."""
    portfolio = await _get_owned_portfolio(db, portfolio_id, current_user.id)
    holding = await _get_portfolio_holding(db, portfolio.id, holding_id)
    await db.delete(holding)
    await db.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{portfolio_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_portfolio(
    portfolio_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_tier("pro")),
) -> Response:
    """Delete an owned portfolio and all of its holdings."""
    portfolio = await _get_owned_portfolio(db, portfolio_id, current_user.id)
    await db.delete(portfolio)
    await db.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{portfolio_id}/export")
async def export_portfolio_csv(
    portfolio_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_tier("pro")),
) -> Response:
    """Export the portfolio holdings table as CSV."""
    portfolio = await _get_owned_portfolio(db, portfolio_id, current_user.id)
    detail = await _build_portfolio_detail(db, portfolio)

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "Symbol",
            "Shares",
            "Cost Basis/Share",
            "Current Price",
            "Current Value",
            "P&L",
            "P&L%",
            "Annual Income",
                "Yield on Cost",
        ]
    )
    for holding in detail.holdings:
        writer.writerow(
            [
                holding.symbol,
                f"{holding.shares:.4f}",
                f"{holding.cost_basis_per_share:.4f}" if holding.cost_basis_per_share is not None else "",
                f"{holding.current_price:.4f}" if holding.current_price is not None else "",
                f"{holding.current_value:.2f}" if holding.current_value is not None else "",
                f"{holding.unrealized_pnl:.2f}" if holding.unrealized_pnl is not None else "",
                f"{holding.unrealized_pnl_pct:.2f}" if holding.unrealized_pnl_pct is not None else "",
                f"{holding.annual_income:.2f}" if holding.annual_income is not None else "",
                f"{holding.yield_on_cost:.2f}" if holding.yield_on_cost is not None else "",
            ]
        )

    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{_portfolio_filename(portfolio.name)}"',
        },
    )
