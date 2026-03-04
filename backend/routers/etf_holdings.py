"""
ETF Holdings API router.

Milestone 22: Powers the ETF Holdings page. Holdings list and available dates.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.calculated_metric import CalculatedMetric
from models.etf_holding import EtfHolding
from models.price import Price
from models.security import Security

# 14 tracked preferred-stock ETFs (must match DATA_DICTIONARY.md and fmp_service.TRACKED_ETF_SYMBOLS)
TRACKED_ETF_SYMBOLS = (
    "PFF", "PGX", "FPE", "PGF", "VRP", "PSK", "PFXF", "PFFD",
    "EPRF", "PFFA", "PFFV", "PFFR", "SPFF", "PFLD",
)

router = APIRouter(prefix="/api/etf-holdings", tags=["etf-holdings"])


class HoldingRow(BaseModel):
    symbol: str
    company_name: str
    sector: str | None
    shares: int | None
    weight_pct: float | None
    market_value: float | None
    last: float | None
    cy: float | None
    matched: bool  # True if this holding maps to a security in our database


class HoldingsResponse(BaseModel):
    etf_symbol: str
    snapshot_date: date
    total_holdings: int
    data: list[HoldingRow]


class DatesResponse(BaseModel):
    etf_symbol: str
    available_dates: list[str]


def _normalize_etf(etf_symbol: str) -> str:
    s = (etf_symbol or "").strip().upper()
    return s if s in TRACKED_ETF_SYMBOLS else ""


def _truncate_company_name(name: str | None, max_len: int = 50) -> str:
    if not name:
        return ""
    return name[:max_len] + ("..." if len(name) > max_len else "")


@router.get("/{etf_symbol}", response_model=HoldingsResponse)
async def get_etf_holdings(
    etf_symbol: str,
    date_param: date | None = Query(None, alias="date", description="Snapshot date (YYYY-MM-DD). Defaults to most recent."),
    sort: str = Query("weight_pct", description="Column to sort by"),
    order: str = Query("desc", description="asc or desc"),
    db: AsyncSession = Depends(get_db),
) -> HoldingsResponse:
    """Holdings list for a specific ETF on a given date. Powers the ETF Holdings page."""
    normalized = _normalize_etf(etf_symbol)
    if not normalized:
        raise HTTPException(status_code=404, detail="ETF symbol not found. Must be one of the 14 tracked ETFs.")

    # Resolve snapshot date: use provided or most recent for this ETF
    snapshot_date: date
    if date_param is not None:
        snapshot_date = date_param
    else:
        r = await db.execute(
            select(func.max(EtfHolding.snapshot_date)).where(
                EtfHolding.etf_symbol == normalized,
            )
        )
        latest = r.scalar_one_or_none()
        if latest is None:
            return HoldingsResponse(
                etf_symbol=normalized,
                snapshot_date=date(1970, 1, 1),  # no data
                total_holdings=0,
                data=[],
            )
        snapshot_date = latest

    # Sort column mapping (allow weight_pct, shares, symbol, etc.)
    order_desc = order.strip().lower() != "asc"
    sort_col = EtfHolding.weight_pct  # default
    if sort == "shares":
        sort_col = EtfHolding.shares
    elif sort == "symbol":
        # Sort by resolved symbol: matched uses Security.symbol, unmatched uses raw_ticker
        sort_col = case(
            (Security.symbol.isnot(None), Security.symbol),
            else_=EtfHolding.raw_ticker,
        )
    elif sort == "market_value":
        sort_col = EtfHolding.market_value

    # Resolved display columns: prefer Security data for matched rows, raw fields for unmatched
    resolved_symbol = case(
        (Security.symbol.isnot(None), Security.symbol),
        else_=EtfHolding.raw_ticker,
    ).label("symbol")
    resolved_name = case(
        (Security.company_name.isnot(None), Security.company_name),
        else_=EtfHolding.raw_name,
    ).label("company_name")
    resolved_sector = case(
        (Security.sector.isnot(None), Security.sector),
        else_=None,
    ).label("sector")
    is_matched = (EtfHolding.security_id.isnot(None)).label("matched")

    q = (
        select(
            resolved_symbol,
            resolved_name,
            resolved_sector,
            EtfHolding.shares,
            EtfHolding.weight_pct,
            EtfHolding.market_value,
            Price.last,
            CalculatedMetric.cy,
            is_matched,
        )
        .select_from(EtfHolding)
        .outerjoin(Security, Security.id == EtfHolding.security_id)
        .outerjoin(Price, Price.security_id == EtfHolding.security_id)
        .outerjoin(CalculatedMetric, CalculatedMetric.security_id == EtfHolding.security_id)
        .where(
            EtfHolding.etf_symbol == normalized,
            EtfHolding.snapshot_date == snapshot_date,
        )
    )
    if order_desc:
        q = q.order_by(sort_col.desc().nullslast(), resolved_symbol.asc())
    else:
        q = q.order_by(sort_col.asc().nullsfirst(), resolved_symbol.asc())

    result = await db.execute(q)
    rows = result.all()

    data = [
        HoldingRow(
            symbol=row.symbol or "",
            company_name=_truncate_company_name(row.company_name),
            sector=row.sector,
            shares=row.shares,
            weight_pct=float(row.weight_pct) if row.weight_pct is not None else None,
            market_value=float(row.market_value) if row.market_value is not None else None,
            last=float(row.last) if row.last is not None else None,
            cy=float(row.cy) if row.cy is not None else None,
            matched=bool(row.matched),
        )
        for row in rows
    ]

    return HoldingsResponse(
        etf_symbol=normalized,
        snapshot_date=snapshot_date,
        total_holdings=len(data),
        data=data,
    )


@router.get("/{etf_symbol}/dates", response_model=DatesResponse)
async def get_etf_holdings_dates(
    etf_symbol: str,
    db: AsyncSession = Depends(get_db),
) -> DatesResponse:
    """List available snapshot dates for an ETF (for the date picker)."""
    normalized = _normalize_etf(etf_symbol)
    if not normalized:
        raise HTTPException(status_code=404, detail="ETF symbol not found. Must be one of the 14 tracked ETFs.")

    r = await db.execute(
        select(EtfHolding.snapshot_date)
        .where(EtfHolding.etf_symbol == normalized)
        .distinct()
        .order_by(EtfHolding.snapshot_date.desc())
    )
    dates = [d.isoformat() for d in r.scalars().all()]

    return DatesResponse(etf_symbol=normalized, available_dates=dates)
