"""
Admin API router.

Milestone 34.1: protected admin route scaffolding.
Includes practical edit endpoints for data correction workflows.
"""

import asyncio
import logging
from datetime import date, timedelta
import os
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from jobs.fetch_etf_holdings import (
    ISHARES_ETF_SYMBOLS,
    INVESCO_ETF_SYMBOLS,
    FIRST_TRUST_ETF_SYMBOLS,
    fetch_and_store_etf_holdings_snapshot,
)
from jobs.fetch_news import fetch_and_store_news
from models.credit_rating import CreditRating
from models.etf_holding import EtfHolding
from models.news_publisher_discovery import NewsPublisherDiscovery
from models.security import Security

logger = logging.getLogger(__name__)

# All ETFs sourced from our own scrapers (no FMP key needed)
SCRAPER_ETF_SYMBOLS: list[str] = sorted(ISHARES_ETF_SYMBOLS | INVESCO_ETF_SYMBOLS | FIRST_TRUST_ETF_SYMBOLS)

# Track in-progress manual fetches to prevent duplicate concurrent runs
_running_fetches: set[str] = set()
_news_fetch_running: bool = False


def _expected_data_date(today: date) -> date:
    """
    Return the date for which ETF holdings data is expected.

    Fund providers always publish the *previous* weekday's holdings.
    If today is Monday, data is for Friday. If today is Wednesday, data is
    for Tuesday. Weekends are never published dates.
    """
    expected = today - timedelta(days=1)
    while expected.weekday() >= 5:  # Saturday=5, Sunday=6
        expected -= timedelta(days=1)
    return expected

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


# ---------------------------------------------------------------------------
# ETF Holdings — status check and manual fetch trigger
# ---------------------------------------------------------------------------

class EtfStatusEntry(BaseModel):
    etf_symbol: str
    source: str
    is_current: bool       # has data for expected_date
    expected_date: str     # the date we expect data for (previous weekday)
    latest_date: str | None
    row_count: int         # rows for expected_date
    is_running: bool


class EtfHoldingsStatusResponse(BaseModel):
    today: str
    expected_date: str     # previous weekday — the date all ETFs should have
    etfs: list[EtfStatusEntry]


class EtfFetchRequest(BaseModel):
    etf_symbols: list[str] | None = None  # None → all scraper ETFs


class EtfFetchResponse(BaseModel):
    triggered: list[str]
    already_running: list[str]
    message: str


def _etf_source(symbol: str) -> str:
    if symbol in ISHARES_ETF_SYMBOLS:
        return "ishares"
    if symbol in INVESCO_ETF_SYMBOLS:
        return "invesco"
    if symbol in FIRST_TRUST_ETF_SYMBOLS:
        return "first_trust"
    return "fmp"


@router.get("/etf-holdings/status", response_model=EtfHoldingsStatusResponse)
async def get_etf_holdings_status(
    _: None = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """
    Return holdings status for every scraper-sourced ETF.

    'is_current' is true when the ETF has data for expected_date, which is the
    previous weekday — fund providers always publish the prior day's holdings.
    """
    today = date.today()
    expected = _expected_data_date(today)
    entries: list[EtfStatusEntry] = []

    for symbol in SCRAPER_ETF_SYMBOLS:
        latest_result = await db.execute(
            select(func.max(EtfHolding.snapshot_date)).where(
                EtfHolding.etf_symbol == symbol
            )
        )
        latest_date: date | None = latest_result.scalar()

        count_result = await db.execute(
            select(func.count()).where(
                EtfHolding.etf_symbol == symbol,
                EtfHolding.snapshot_date == expected,
            )
        )
        row_count: int = count_result.scalar() or 0

        entries.append(EtfStatusEntry(
            etf_symbol=symbol,
            source=_etf_source(symbol),
            is_current=latest_date == expected,
            expected_date=expected.isoformat(),
            latest_date=latest_date.isoformat() if latest_date else None,
            row_count=row_count,
            is_running=symbol in _running_fetches,
        ))

    return EtfHoldingsStatusResponse(
        today=today.isoformat(),
        expected_date=expected.isoformat(),
        etfs=entries,
    )


@router.post("/etf-holdings/fetch", response_model=EtfFetchResponse)
async def trigger_etf_holdings_fetch(
    body: EtfFetchRequest,
    _: None = Depends(require_admin),
) -> Any:
    """
    Trigger a background ETF holdings fetch for the requested symbols.

    Returns immediately — the fetch runs asynchronously. Poll
    GET /api/admin/etf-holdings/status to check when data arrives.
    """
    requested = [s.strip().upper() for s in (body.etf_symbols or SCRAPER_ETF_SYMBOLS)]
    invalid = [s for s in requested if s not in SCRAPER_ETF_SYMBOLS]
    if invalid:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown scraper ETFs: {invalid}. Valid: {SCRAPER_ETF_SYMBOLS}",
        )

    triggered: list[str] = []
    already_running: list[str] = []

    for symbol in requested:
        if symbol in _running_fetches:
            already_running.append(symbol)
            continue
        _running_fetches.add(symbol)
        asyncio.create_task(_background_fetch(symbol))
        triggered.append(symbol)

    parts: list[str] = []
    if triggered:
        parts.append(f"Triggered: {', '.join(triggered)}")
    if already_running:
        parts.append(f"Already running: {', '.join(already_running)}")

    return EtfFetchResponse(
        triggered=triggered,
        already_running=already_running,
        message=" | ".join(parts) or "Nothing to do.",
    )


# ---------------------------------------------------------------------------
# News Fetch — manual trigger for fetch_news job
# ---------------------------------------------------------------------------

class NewsFetchResponse(BaseModel):
    symbols_queried: int
    articles_fetched: int
    articles_inserted: int
    articles_updated: int
    articles_skipped: int
    errors: list[str]
    message: str


@router.post("/news/fetch", response_model=NewsFetchResponse)
async def trigger_news_fetch(
    _: None = Depends(require_admin),
) -> NewsFetchResponse:
    """
    Run the news fetch job once: fetch FMP stock news for all DB common-stock
    symbols, upsert into news_articles. Blocks until complete. Only one run
    at a time; returns 409 if already running.
    """
    global _news_fetch_running
    if _news_fetch_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="News fetch is already running. Wait for it to finish.",
        )
    _news_fetch_running = True
    try:
        result = await fetch_and_store_news()
        message_parts = [
            f"Fetched {result.articles_fetched} articles",
            f"new={result.articles_inserted}",
            f"updated={result.articles_updated}",
        ]
        if result.errors:
            message_parts.append(f"{len(result.errors)} errors")
        return NewsFetchResponse(
            symbols_queried=result.symbols_queried,
            articles_fetched=result.articles_fetched,
            articles_inserted=result.articles_inserted,
            articles_updated=result.articles_updated,
            articles_skipped=result.articles_skipped,
            errors=result.errors,
            message=" | ".join(message_parts),
        )
    finally:
        _news_fetch_running = False


# ---------------------------------------------------------------------------
# News Publisher Audit — scout job audit data from news_publisher_discoveries
# ---------------------------------------------------------------------------

class NewsPublisherAuditEntry(BaseModel):
    id: int
    site: str
    first_seen: str
    last_seen: str
    article_count: int
    example_headline: str | None
    is_classified: bool


class NewsPublisherAuditResponse(BaseModel):
    entries: list[NewsPublisherAuditEntry]
    total: int


@router.get("/news-publisher-audit", response_model=NewsPublisherAuditResponse)
async def get_news_publisher_audit(
    _: None = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> NewsPublisherAuditResponse:
    """
    Return all rows from news_publisher_discoveries for admin analysis.

    Populated by the scout_news_publishers job (3x/day). Use this to see
    which publishers are classified vs unclassified and to add new sites
    to PUBLISHER_SECTION_MAP in news_classifier.py.
    """
    stmt = (
        select(NewsPublisherDiscovery)
        .order_by(NewsPublisherDiscovery.last_seen.desc())
    )
    result = await db.execute(stmt)
    rows = result.scalars().all()

    entries = [
        NewsPublisherAuditEntry(
            id=r.id,
            site=r.site,
            first_seen=r.first_seen.isoformat() if r.first_seen else "",
            last_seen=r.last_seen.isoformat() if r.last_seen else "",
            article_count=r.article_count,
            example_headline=r.example_headline,
            is_classified=r.is_classified,
        )
        for r in rows
    ]
    return NewsPublisherAuditResponse(entries=entries, total=len(entries))


async def _background_fetch(symbol: str) -> None:
    """Run a single ETF holdings fetch and clear the running flag when done."""
    try:
        logger.info("Manual ETF fetch started for %s.", symbol)
        result = await fetch_and_store_etf_holdings_snapshot(etf_symbol=symbol)
        logger.info(
            "Manual ETF fetch completed for %s: fetched=%d matched=%d unmatched=%d "
            "inserted=%d updated=%d errors=%d",
            symbol,
            result.fetched_rows,
            result.matched_rows,
            result.unmatched_rows,
            result.inserted_rows,
            result.updated_rows,
            len(result.errors),
        )
        if result.errors:
            logger.warning("Manual ETF fetch errors for %s: %s", symbol, result.errors[:5])
    except Exception:
        logger.exception("Manual ETF fetch failed for %s.", symbol)
    finally:
        _running_fetches.discard(symbol)
