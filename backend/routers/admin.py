"""
Admin API router.

Milestone 34.1: protected admin route scaffolding.
Includes practical edit endpoints for data correction workflows.
"""

from datetime import date
import os

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.credit_rating import CreditRating
from models.security import Security

router = APIRouter(prefix="/api/admin", tags=["admin"])


def require_admin(x_admin_key: str | None = Header(None)) -> None:
    """
    Temporary admin guard until JWT roles are implemented.

    Uses X-Admin-Key header and ADMIN_API_KEY env var.
    """
    expected_key = os.getenv("ADMIN_API_KEY", "dev-admin-key-change-me")
    if not x_admin_key or x_admin_key != expected_key:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required.",
        )


class SecuritySummary(BaseModel):
    symbol: str
    company_name: str


class AdminSecurityResponse(BaseModel):
    symbol: str
    company_name: str
    common_stock_symbol: str | None = None
    cusip: str | None = None
    sector: str | None = None
    sic_classification: str | None = None
    gics_industry: str | None = None
    security_type: str | None = None
    rate_type: str | None = None
    fi_type: str | None = None
    exchange: str | None = None
    par: float | None = None
    coupon: float | None = None
    annual_amount: float | None = None
    frequency: int | None = None
    distribution_dates: str | None = None
    call_date: date | None = None
    maturity_date: date | None = None
    is_cumulative: bool
    is_suspended: bool
    issue_size: int | None = None
    market_cap: float | None = None
    seniority: str | None = None
    is_tax_deductible: bool | None = None

    sp_rating: str | None = None
    sp_outlook: str | None = None
    sp_date: date | None = None
    moodys_rating: str | None = None
    moodys_outlook: str | None = None
    moodys_date: date | None = None
    fitch_rating: str | None = None
    fitch_outlook: str | None = None
    fitch_date: date | None = None


class SecurityUpdateRequest(BaseModel):
    company_name: str | None = None
    common_stock_symbol: str | None = None
    cusip: str | None = None
    sector: str | None = None
    sic_classification: str | None = None
    gics_industry: str | None = None
    security_type: str | None = None
    rate_type: str | None = None
    fi_type: str | None = None
    exchange: str | None = None
    par: float | None = None
    coupon: float | None = None
    annual_amount: float | None = None
    frequency: int | None = None
    distribution_dates: str | None = None
    call_date: date | None = None
    maturity_date: date | None = None
    is_cumulative: bool | None = None
    is_suspended: bool | None = None
    issue_size: int | None = None
    market_cap: float | None = None
    seniority: str | None = None
    is_tax_deductible: bool | None = None


class CreditRatingsUpdateRequest(BaseModel):
    sp_rating: str | None = None
    sp_outlook: str | None = None
    sp_date: date | None = None
    moodys_rating: str | None = None
    moodys_outlook: str | None = None
    moodys_date: date | None = None
    fitch_rating: str | None = None
    fitch_outlook: str | None = None
    fitch_date: date | None = None


async def _get_security_by_symbol(db: AsyncSession, symbol: str) -> Security:
    normalized = symbol.strip().lower()
    stmt = select(Security).where(func.lower(Security.symbol) == normalized)
    result = await db.execute(stmt)
    security = result.scalar_one_or_none()
    if security is None:
        raise HTTPException(status_code=404, detail=f"Security '{symbol}' not found.")
    return security


async def _get_credit_rating(db: AsyncSession, security_id: int) -> CreditRating | None:
    result = await db.execute(
        select(CreditRating).where(CreditRating.security_id == security_id)
    )
    return result.scalar_one_or_none()


@router.get("/securities/search", response_model=list[SecuritySummary])
async def search_securities(
    q: str = Query(..., min_length=1, description="Search by symbol or company name"),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_admin),
) -> list[SecuritySummary]:
    query = q.strip()
    if not query:
        return []

    ilike = f"%{query}%"
    stmt = (
        select(Security.symbol, Security.company_name)
        .where((Security.symbol.ilike(ilike)) | (Security.company_name.ilike(ilike)))
        .order_by(Security.symbol.asc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    return [
        SecuritySummary(symbol=row.symbol, company_name=row.company_name)
        for row in result.all()
    ]


@router.get("/securities/{symbol}", response_model=AdminSecurityResponse)
async def get_security_for_admin(
    symbol: str,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_admin),
) -> AdminSecurityResponse:
    security = await _get_security_by_symbol(db, symbol)
    credit_rating = await _get_credit_rating(db, security.id)

    return AdminSecurityResponse(
        symbol=security.symbol,
        company_name=security.company_name,
        common_stock_symbol=security.common_stock_symbol,
        cusip=security.cusip,
        sector=security.sector,
        sic_classification=security.sic_classification,
        gics_industry=security.gics_industry,
        security_type=security.security_type,
        rate_type=security.rate_type,
        fi_type=security.fi_type,
        exchange=security.exchange,
        par=float(security.par) if security.par is not None else None,
        coupon=float(security.coupon) if security.coupon is not None else None,
        annual_amount=float(security.annual_amount) if security.annual_amount is not None else None,
        frequency=security.frequency,
        distribution_dates=security.distribution_dates,
        call_date=security.call_date,
        maturity_date=security.maturity_date,
        is_cumulative=security.is_cumulative,
        is_suspended=security.is_suspended,
        issue_size=security.issue_size,
        market_cap=float(security.market_cap) if security.market_cap is not None else None,
        seniority=security.seniority,
        is_tax_deductible=security.is_tax_deductible,
        sp_rating=credit_rating.sp_rating if credit_rating else None,
        sp_outlook=credit_rating.sp_outlook if credit_rating else None,
        sp_date=credit_rating.sp_date if credit_rating else None,
        moodys_rating=credit_rating.moodys_rating if credit_rating else None,
        moodys_outlook=credit_rating.moodys_outlook if credit_rating else None,
        moodys_date=credit_rating.moodys_date if credit_rating else None,
        fitch_rating=credit_rating.fitch_rating if credit_rating else None,
        fitch_outlook=credit_rating.fitch_outlook if credit_rating else None,
        fitch_date=credit_rating.fitch_date if credit_rating else None,
    )


@router.put("/securities/{symbol}", response_model=AdminSecurityResponse)
async def update_security(
    symbol: str,
    body: SecurityUpdateRequest,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_admin),
) -> AdminSecurityResponse:
    security = await _get_security_by_symbol(db, symbol)
    updates = body.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided for update.")

    for field_name, field_value in updates.items():
        setattr(security, field_name, field_value)

    await db.flush()
    return await get_security_for_admin(symbol=security.symbol, db=db)


@router.put("/credit-ratings/{symbol}", response_model=AdminSecurityResponse)
async def update_credit_ratings(
    symbol: str,
    body: CreditRatingsUpdateRequest,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_admin),
) -> AdminSecurityResponse:
    security = await _get_security_by_symbol(db, symbol)
    updates = body.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(status_code=400, detail="No ratings fields provided for update.")

    credit_rating = await _get_credit_rating(db, security.id)
    if credit_rating is None:
        credit_rating = CreditRating(security_id=security.id)
        db.add(credit_rating)

    for field_name, field_value in updates.items():
        setattr(credit_rating, field_name, field_value)

    await db.flush()
    return await get_security_for_admin(symbol=security.symbol, db=db)
