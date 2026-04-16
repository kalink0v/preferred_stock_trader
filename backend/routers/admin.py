"""
Admin API router.

Milestone 34.1: protected admin route scaffolding.
Includes practical edit endpoints for data correction workflows.
"""

import asyncio
import csv
import io
import logging
import time as _time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_current_user
from config import settings
from database import get_db
from jobs.backfill_dividends import backfill_dividend_history
from jobs.backfill_price_history import backfill_price_history_52w
from jobs.classify_news import classify_unprocessed_news
from jobs.classify_sec_filings import classify_recent_sec_filings
from jobs.sync_cik_mappings import sync_cik_mappings
from jobs.enrich_summaries import enrich_news_summaries, enrich_sec_summaries
from jobs.dedupe_pff_etf_holdings import dedupe_pff_etf_holdings
from jobs.fetch_benchmarks import fetch_and_store_benchmark_rates
from jobs.fetch_dividends import fetch_and_store_dividends_daily
from jobs.fetch_earnings import fetch_and_store_earnings
from jobs.fetch_etf_holdings import (
    ALL_SUPPORTED_ETF_SYMBOLS,
    ISHARES_ETF_SYMBOLS,
    INVESCO_ETF_SYMBOLS,
    FIRST_TRUST_ETF_SYMBOLS,
    fetch_and_store_etf_holdings_snapshot,
    get_scraper_circuit_status,
)
from jobs.fetch_news import fetch_and_store_news
from jobs.fetch_prices import fetch_and_store_prices_for_universe
from jobs.scout_news_publishers import scout_news_publishers
from calculations.batch_cy import run_cy_batch
from models.calculated_metric import CalculatedMetric
from models.credit_rating import CreditRating
from models.email_log import EmailLog
from models.dividend import Dividend
from models.etf_holding import EtfHolding
from models.news_article import NewsArticle
from models.news_publisher_discovery import NewsPublisherDiscovery
from models.price import Price
from models.security import Security
from models.user import User
from rate_limit import limiter
from services.api_cache import invalidate_securities_cache
from services.job_log import job_log
from services.keyword_prefilter import is_noise
from services.data_freshness import check_data_freshness

logger = logging.getLogger(__name__)

# All ETFs the system supports (official-site scrapers only)
ALL_ADMIN_ETF_SYMBOLS: list[str] = sorted(ALL_SUPPORTED_ETF_SYMBOLS)

# Track in-progress manual fetches to prevent duplicate concurrent runs
_running_fetches: set[str] = set()
_news_fetch_running: bool = False
_news_classify_running: bool = False
_news_scout_running: bool = False
_sec_filing_classify_running: bool = False
_prices_fetch_running: bool = False
_dividends_fetch_running: bool = False
_dividends_backfill_running: bool = False
_price_history_backfill_running: bool = False
_benchmarks_fetch_running: bool = False
_calculations_running: bool = False
_earnings_fetch_running: bool = False
_pff_holdings_dedupe_running: bool = False
_news_enrich_running: bool = False
_sec_enrich_running: bool = False
_sync_cik_running: bool = False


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


def _ensure_admin_user(current_user: User) -> User:
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required.",
        )
    return current_user


async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """
    Admin guard backed by authenticated user roles.

    Requires a valid bearer token and `users.is_admin = true`.
    """
    return _ensure_admin_user(current_user)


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
    symbol: str | None = Field(default=None, min_length=1, max_length=20)
    company_name: str | None = Field(default=None, max_length=255)
    common_stock_symbol: str | None = Field(default=None, max_length=20)
    cusip: str | None = Field(default=None, max_length=9)
    sector: str | None = Field(default=None, max_length=100)
    sic_classification: str | None = Field(default=None, max_length=100)
    gics_industry: str | None = Field(default=None, max_length=100)
    security_type: str | None = Field(default=None, max_length=50)
    rate_type: str | None = Field(default=None, max_length=50)
    fi_type: str | None = Field(default=None, max_length=50)
    exchange: str | None = Field(default=None, max_length=20)
    par: float | None = Field(default=None, ge=0)
    coupon: float | None = Field(default=None, ge=0)
    annual_amount: float | None = Field(default=None, ge=0)
    frequency: int | None = Field(default=None, ge=1, le=12)
    distribution_dates: str | None = Field(default=None, max_length=100)
    call_date: date | None = None
    maturity_date: date | None = None
    is_cumulative: bool | None = None
    is_suspended: bool | None = None
    issue_size: int | None = Field(default=None, ge=0)
    market_cap: float | None = Field(default=None, ge=0)
    seniority: str | None = Field(default=None, max_length=50)
    is_tax_deductible: bool | None = None


class SecurityCreateRequest(SecurityUpdateRequest):
    symbol: str = Field(..., min_length=1, max_length=20)
    company_name: str = Field(..., min_length=1, max_length=255)


class CreditRatingsUpdateRequest(BaseModel):
    sp_rating: str | None = Field(default=None, max_length=20)
    sp_outlook: str | None = Field(default=None, max_length=20)
    sp_date: date | None = None
    moodys_rating: str | None = Field(default=None, max_length=20)
    moodys_outlook: str | None = Field(default=None, max_length=20)
    moodys_date: date | None = None
    fitch_rating: str | None = Field(default=None, max_length=20)
    fitch_outlook: str | None = Field(default=None, max_length=20)
    fitch_date: date | None = None


class BulkCreditRatingsUploadResponse(BaseModel):
    rows_processed: int
    rows_updated: int
    rows_skipped: int
    errors: list[str]


class DataQualityBucket(BaseModel):
    count: int
    symbols: list[SecuritySummary]


class DataQualityResponse(BaseModel):
    total_securities: int
    missing_prices: int
    missing_credit_ratings: int
    missing_dividends_last_90d: int
    suspended_dividends: int
    stale_calculations: int
    missing_call_date: int
    missing_maturity_date: int
    missing_prices_details: DataQualityBucket
    missing_credit_ratings_details: DataQualityBucket
    missing_dividends_last_90d_details: DataQualityBucket
    suspended_dividends_details: DataQualityBucket
    stale_calculations_details: DataQualityBucket
    missing_call_date_details: DataQualityBucket
    missing_maturity_date_details: DataQualityBucket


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


def _trim_string(value: str | None) -> str | None:
    if value is None:
        return None
    trimmed = value.strip()
    return trimmed or None


def _normalize_security_fields(data: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(data)
    if "symbol" in normalized and normalized["symbol"] is not None:
        normalized["symbol"] = normalized["symbol"].strip()
    if "company_name" in normalized and normalized["company_name"] is not None:
        normalized["company_name"] = normalized["company_name"].strip()
    if "common_stock_symbol" in normalized and normalized["common_stock_symbol"] is not None:
        normalized["common_stock_symbol"] = normalized["common_stock_symbol"].strip().upper()
    if "cusip" in normalized and normalized["cusip"] is not None:
        normalized["cusip"] = normalized["cusip"].strip().upper()
    for key in (
        "sector",
        "sic_classification",
        "gics_industry",
        "security_type",
        "rate_type",
        "fi_type",
        "exchange",
        "distribution_dates",
        "seniority",
    ):
        if key in normalized:
            normalized[key] = _trim_string(normalized[key])
    return normalized


def _build_admin_security_response(
    security: Security,
    credit_rating: CreditRating | None,
) -> AdminSecurityResponse:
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


def _parse_csv_date(value: str, row_number: int, field_name: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(
            f"Row {row_number}: invalid {field_name} '{value}'. Expected YYYY-MM-DD."
        ) from exc


def _top_security_summaries(securities: list[Security], limit: int = 25) -> list[SecuritySummary]:
    return [
        SecuritySummary(symbol=security.symbol, company_name=security.company_name)
        for security in sorted(securities, key=lambda item: item.symbol)[:limit]
    ]


@router.get("/securities/search", response_model=list[SecuritySummary])
@limiter.limit("120/minute")
async def search_securities(
    request: Request,
    q: str = Query(..., min_length=1, description="Search by symbol or company name"),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_admin),
) -> list[SecuritySummary]:
    _ = request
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
@limiter.limit("120/minute")
async def get_security_for_admin(
    request: Request,
    symbol: str,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_admin),
) -> AdminSecurityResponse:
    _ = request
    security = await _get_security_by_symbol(db, symbol)
    credit_rating = await _get_credit_rating(db, security.id)
    return _build_admin_security_response(security, credit_rating)


@router.put("/securities/{symbol}", response_model=AdminSecurityResponse)
async def update_security(
    symbol: str,
    body: SecurityUpdateRequest,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_admin),
) -> AdminSecurityResponse:
    security = await _get_security_by_symbol(db, symbol)
    updates = _normalize_security_fields(body.model_dump(exclude_unset=True))
    if updates.get("symbol") is None:
        updates.pop("symbol", None)

    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided for update.")

    if "symbol" in updates and updates["symbol"].upper() != security.symbol.upper():
        exists = await db.execute(
            select(Security.id).where(func.lower(Security.symbol) == updates["symbol"].lower())
        )
        if exists.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=409,
                detail=f"Symbol '{updates['symbol']}' is already in use.",
            )

    for field_name, field_value in updates.items():
        setattr(security, field_name, field_value)

    await db.flush()
    credit_rating = await _get_credit_rating(db, security.id)
    return _build_admin_security_response(security, credit_rating)


@router.post("/securities", response_model=AdminSecurityResponse, status_code=status.HTTP_201_CREATED)
async def create_security(
    body: SecurityCreateRequest,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_admin),
) -> AdminSecurityResponse:
    payload = _normalize_security_fields(body.model_dump())
    symbol = payload["symbol"]
    if not symbol:
        raise HTTPException(status_code=400, detail="Symbol is required.")
    if not payload["company_name"]:
        raise HTTPException(status_code=400, detail="Company name is required.")

    existing = await db.execute(
        select(Security.id).where(func.lower(Security.symbol) == symbol.lower())
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail=f"Security '{symbol}' already exists.")

    security = Security(**payload)
    db.add(security)
    await db.flush()
    return _build_admin_security_response(security, None)


@router.delete("/securities/{symbol}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_security(
    symbol: str,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_admin),
) -> None:
    security = await _get_security_by_symbol(db, symbol)
    await db.execute(delete(Security).where(Security.id == security.id))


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
    credit_rating = await _get_credit_rating(db, security.id)
    return _build_admin_security_response(security, credit_rating)


@router.post("/credit-ratings/bulk", response_model=BulkCreditRatingsUploadResponse)
async def bulk_upload_credit_ratings(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_admin),
) -> BulkCreditRatingsUploadResponse:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Upload a .csv file.")

    contents = await file.read()
    try:
        decoded = contents.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8 encoded.") from exc

    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV must include a header row.")

    normalized_fieldnames = {name.strip() for name in reader.fieldnames if name}
    if "symbol" not in normalized_fieldnames:
        raise HTTPException(status_code=400, detail="CSV header must include 'symbol'.")

    supported_fields = {
        "sp_rating",
        "sp_outlook",
        "sp_date",
        "moodys_rating",
        "moodys_outlook",
        "moodys_date",
        "fitch_rating",
        "fitch_outlook",
        "fitch_date",
    }
    if not normalized_fieldnames.intersection(supported_fields):
        raise HTTPException(
            status_code=400,
            detail="CSV must include at least one supported ratings column.",
        )

    rows_processed = 0
    rows_updated = 0
    rows_skipped = 0
    errors: list[str] = []

    for row_number, raw_row in enumerate(reader, start=2):
        row = {
            (key.strip() if key else key): (value.strip() if isinstance(value, str) else value)
            for key, value in raw_row.items()
            if key is not None
        }
        if not any((value or "").strip() for value in row.values() if isinstance(value, str)):
            rows_skipped += 1
            continue

        rows_processed += 1
        symbol = (row.get("symbol") or "").strip().upper()
        if not symbol:
            rows_skipped += 1
            errors.append(f"Row {row_number}: symbol is required.")
            continue

        updates: dict[str, Any] = {}
        try:
            for field_name in supported_fields:
                raw_value = row.get(field_name)
                if raw_value is None:
                    continue
                if not raw_value:
                    continue
                if field_name.endswith("_date"):
                    updates[field_name] = _parse_csv_date(raw_value, row_number, field_name)
                else:
                    updates[field_name] = raw_value
        except ValueError as exc:
            rows_skipped += 1
            errors.append(str(exc))
            continue

        if not updates:
            rows_skipped += 1
            errors.append(f"Row {row_number}: no ratings values provided for '{symbol}'.")
            continue

        try:
            security = await _get_security_by_symbol(db, symbol)
        except HTTPException:
            rows_skipped += 1
            errors.append(f"Row {row_number}: security '{symbol}' not found.")
            continue

        credit_rating = await _get_credit_rating(db, security.id)
        if credit_rating is None:
            credit_rating = CreditRating(security_id=security.id)
            db.add(credit_rating)

        for field_name, field_value in updates.items():
            setattr(credit_rating, field_name, field_value)
        rows_updated += 1

    await db.flush()
    return BulkCreditRatingsUploadResponse(
        rows_processed=rows_processed,
        rows_updated=rows_updated,
        rows_skipped=rows_skipped,
        errors=errors,
    )


@router.get("/data-quality", response_model=DataQualityResponse)
@limiter.limit("120/minute")
async def get_data_quality_dashboard(
    request: Request,
    _: None = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> DataQualityResponse:
    _ = request
    securities = (
        await db.execute(select(Security).order_by(Security.symbol.asc()))
    ).scalars().all()
    credit_ratings = (
        await db.execute(select(CreditRating))
    ).scalars().all()
    prices = (
        await db.execute(select(Price))
    ).scalars().all()
    calculated_metrics = (
        await db.execute(select(CalculatedMetric))
    ).scalars().all()

    recent_dividend_cutoff = date.today() - timedelta(days=90)
    recent_dividend_rows = (
        await db.execute(
            select(Dividend.security_id)
            .where(Dividend.ex_date >= recent_dividend_cutoff)
            .distinct()
        )
    ).all()

    ratings_by_security_id = {rating.security_id: rating for rating in credit_ratings}
    prices_by_security_id = {price.security_id: price for price in prices}
    metrics_by_security_id = {metric.security_id: metric for metric in calculated_metrics}
    dividend_security_ids = {row.security_id for row in recent_dividend_rows}

    missing_prices: list[Security] = []
    missing_credit_ratings: list[Security] = []
    missing_dividends_last_90d: list[Security] = []
    suspended_dividends: list[Security] = []
    stale_calculations: list[Security] = []
    missing_call_date: list[Security] = []
    missing_maturity_date: list[Security] = []

    for security in securities:
        price = prices_by_security_id.get(security.id)
        rating = ratings_by_security_id.get(security.id)
        metric = metrics_by_security_id.get(security.id)

        has_price = price is not None and price.last is not None
        has_any_rating = rating is not None and any(
            [rating.sp_rating, rating.moodys_rating, rating.fitch_rating]
        )
        has_recent_dividend = security.id in dividend_security_ids

        if not has_price:
            missing_prices.append(security)
        if not has_any_rating:
            missing_credit_ratings.append(security)
        if not has_recent_dividend:
            missing_dividends_last_90d.append(security)
        if security.is_suspended:
            suspended_dividends.append(security)
        if security.call_date is None:
            missing_call_date.append(security)
        if security.maturity_date is None:
            missing_maturity_date.append(security)

        calculation_is_stale = metric is None
        if metric is not None and price is not None and price.fetched_at is not None:
            calculation_is_stale = calculation_is_stale or metric.calculated_at < price.fetched_at
        if metric is not None and security.updated_at is not None:
            calculation_is_stale = calculation_is_stale or metric.calculated_at < security.updated_at
        if calculation_is_stale:
            stale_calculations.append(security)

    return DataQualityResponse(
        total_securities=len(securities),
        missing_prices=len(missing_prices),
        missing_credit_ratings=len(missing_credit_ratings),
        missing_dividends_last_90d=len(missing_dividends_last_90d),
        suspended_dividends=len(suspended_dividends),
        stale_calculations=len(stale_calculations),
        missing_call_date=len(missing_call_date),
        missing_maturity_date=len(missing_maturity_date),
        missing_prices_details=DataQualityBucket(
            count=len(missing_prices),
            symbols=_top_security_summaries(missing_prices),
        ),
        missing_credit_ratings_details=DataQualityBucket(
            count=len(missing_credit_ratings),
            symbols=_top_security_summaries(missing_credit_ratings),
        ),
        missing_dividends_last_90d_details=DataQualityBucket(
            count=len(missing_dividends_last_90d),
            symbols=_top_security_summaries(missing_dividends_last_90d),
        ),
        suspended_dividends_details=DataQualityBucket(
            count=len(suspended_dividends),
            symbols=_top_security_summaries(suspended_dividends),
        ),
        stale_calculations_details=DataQualityBucket(
            count=len(stale_calculations),
            symbols=_top_security_summaries(stale_calculations),
        ),
        missing_call_date_details=DataQualityBucket(
            count=len(missing_call_date),
            symbols=_top_security_summaries(missing_call_date),
        ),
        missing_maturity_date_details=DataQualityBucket(
            count=len(missing_maturity_date),
            symbols=_top_security_summaries(missing_maturity_date),
        ),
    )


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
    etf_symbols: list[Annotated[str, Field(max_length=20)]] | None = Field(
        default=None,
        max_length=50,
    )  # None → all scraper ETFs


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
    return "unknown"


@router.get("/etf-holdings/status", response_model=EtfHoldingsStatusResponse)
@limiter.limit("120/minute")
async def get_etf_holdings_status(
    request: Request,
    _: None = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Any:
    _ = request
    """
    Return holdings status for every supported ETF (official-site scrapers only).

    'is_current' is true when the ETF has data for expected_date, which is the
    previous weekday — fund providers always publish the prior day's holdings.
    """
    today = date.today()
    expected = _expected_data_date(today)
    entries: list[EtfStatusEntry] = []

    for symbol in ALL_ADMIN_ETF_SYMBOLS:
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
    requested = [s.strip().upper() for s in (body.etf_symbols or ALL_ADMIN_ETF_SYMBOLS)]
    invalid = [s for s in requested if s not in ALL_SUPPORTED_ETF_SYMBOLS]
    if invalid:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown ETFs: {invalid}. Valid: {ALL_ADMIN_ETF_SYMBOLS}",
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


class PffHoldingsDedupeResponse(BaseModel):
    snapshot_dates_checked: int
    duplicate_groups_found: int
    rows_deleted: int
    deleted_row_ids_sample: list[int]
    duration_ms: int
    message: str


@router.post("/etf-holdings/dedupe-pff", response_model=PffHoldingsDedupeResponse)
@limiter.limit("30/minute")
async def trigger_pff_holdings_dedupe(
    request: Request,
    _: None = Depends(require_admin),
) -> PffHoldingsDedupeResponse:
    """
    Scan PFF `etf_holdings` rows and delete duplicates for the same preferred
    ticker within each snapshot_date. Keeps the matched row (security_id set)
    when present, else the highest market_value, else lowest id.
    Blocks until complete; 409 if a dedupe run is already in progress.
    """
    _ = request
    global _pff_holdings_dedupe_running
    if _pff_holdings_dedupe_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="PFF holdings deduplication is already running.",
        )
    _pff_holdings_dedupe_running = True
    t0 = _time.monotonic()
    try:
        result = await dedupe_pff_etf_holdings()
        duration_ms = int((_time.monotonic() - t0) * 1000)
        await job_log.record(
            "pff_holdings_dedupe",
            "manual",
            "ok",
            {
                "snapshot_dates_checked": result.snapshot_dates_checked,
                "duplicate_groups_found": result.duplicate_groups_found,
                "rows_deleted": result.rows_deleted,
                "deleted_row_ids_sample": result.deleted_row_ids[:50],
            },
            duration_ms=duration_ms,
        )
        msg = (
            f"Checked {result.snapshot_dates_checked} snapshot date(s); "
            f"removed {result.rows_deleted} duplicate row(s) "
            f"in {result.duplicate_groups_found} group(s)."
        )
        return PffHoldingsDedupeResponse(
            snapshot_dates_checked=result.snapshot_dates_checked,
            duplicate_groups_found=result.duplicate_groups_found,
            rows_deleted=result.rows_deleted,
            deleted_row_ids_sample=result.deleted_row_ids[:50],
            duration_ms=duration_ms,
            message=msg,
        )
    except Exception as exc:
        await job_log.record(
            "pff_holdings_dedupe",
            "manual",
            "error",
            {},
            duration_ms=int((_time.monotonic() - t0) * 1000),
            error_message=str(exc),
        )
        raise
    finally:
        _pff_holdings_dedupe_running = False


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
    t0 = _time.monotonic()
    try:
        result = await fetch_and_store_news()
        message_parts = [
            f"Fetched {result.articles_fetched} articles",
            f"new={result.articles_inserted}",
            f"updated={result.articles_updated}",
        ]
        if result.errors:
            message_parts.append(f"{len(result.errors)} errors")
        await job_log.record(
            "news_fetch", "manual",
            "error" if result.errors else "ok",
            {
                "symbols": result.symbols_queried,
                "fetched": result.articles_fetched,
                "inserted": result.articles_inserted,
                "updated": result.articles_updated,
                "skipped": result.articles_skipped,
                "errors": len(result.errors),
            },
            duration_ms=int((_time.monotonic() - t0) * 1000),
            error_message=result.errors[0] if result.errors else None,
        )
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
# News Classification -- manual trigger for classify_news job
# ---------------------------------------------------------------------------

class NewsClassifyResponse(BaseModel):
    articles_processed: int
    high: int
    medium: int
    low: int
    errors: int
    avg_latency_ms: float
    total_tokens_used: int
    skipped_no_llm_key: bool
    error_messages: list[str]
    message: str


@router.post("/news/classify", response_model=NewsClassifyResponse)
async def trigger_news_classify(
    _: None = Depends(require_admin),
) -> NewsClassifyResponse:
    """
    Run the LLM news classification job once: classify all news_articles with
    keyword_score >= 3 and impact_level IS NULL. Blocks until complete.
    Returns 409 if already running, 503 if LLM_API_KEY is not configured.
    """
    global _news_classify_running
    if _news_classify_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="News classification is already running. Wait for it to finish.",
        )
    if not (settings.llm_api_key or "").strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LLM_API_KEY is not configured. Add it to .env to enable classification.",
        )
    _news_classify_running = True
    t0 = _time.monotonic()
    try:
        result = await classify_unprocessed_news()
        message_parts = [
            f"Processed {result.articles_processed} articles",
            f"high={result.high}",
            f"medium={result.medium}",
            f"low={result.low}",
        ]
        if result.errors:
            message_parts.append(f"{result.errors} errors")
        await job_log.record(
            "news_classify", "manual",
            "error" if result.errors else "ok",
            {
                "processed": result.articles_processed,
                "high": result.high,
                "medium": result.medium,
                "low": result.low,
                "tokens": result.total_tokens_used,
                "avg_latency_ms": round(result.avg_latency_ms),
                "errors": result.errors,
            },
            duration_ms=int((_time.monotonic() - t0) * 1000),
            error_message=result.error_messages[0] if result.error_messages else None,
        )
        return NewsClassifyResponse(
            articles_processed=result.articles_processed,
            high=result.high,
            medium=result.medium,
            low=result.low,
            errors=result.errors,
            avg_latency_ms=round(result.avg_latency_ms, 1),
            total_tokens_used=result.total_tokens_used,
            skipped_no_llm_key=result.skipped_no_llm_key,
            error_messages=result.error_messages,
            message=" | ".join(message_parts),
        )
    finally:
        _news_classify_running = False


# ---------------------------------------------------------------------------
# News: backfill ai_summary for existing high/medium articles
# ---------------------------------------------------------------------------

class EnrichSummariesResponse(BaseModel):
    enriched: int
    skipped: int
    errors: int
    duration_ms: int
    error_messages: list[str]
    message: str


@router.post("/news/enrich-summaries", response_model=EnrichSummariesResponse)
async def trigger_news_enrich_summaries(
    limit: int = Query(default=20, ge=1, le=200),
    _: None = Depends(require_admin),
) -> EnrichSummariesResponse:
    """
    Backfill ai_summary, trader_action, and expected_price_move on the latest
    ``limit`` high/medium news articles that have ai_summary IS NULL.
    Blocks until complete. Returns 409 if already running.
    """
    global _news_enrich_running
    if _news_enrich_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="News summary enrichment is already running.",
        )
    if not (settings.llm_api_key or "").strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LLM_API_KEY is not configured.",
        )
    _news_enrich_running = True
    t0 = _time.monotonic()
    try:
        result = await enrich_news_summaries(limit=limit)
        duration_ms = int((_time.monotonic() - t0) * 1000)
        await job_log.record(
            "news_enrich_summaries", "manual",
            "error" if result.errors else "ok",
            {"enriched": result.enriched, "skipped": result.skipped, "errors": result.errors},
            duration_ms=duration_ms,
            error_message=result.error_messages[0] if result.error_messages else None,
        )
        return EnrichSummariesResponse(
            enriched=result.enriched,
            skipped=result.skipped,
            errors=result.errors,
            duration_ms=duration_ms,
            error_messages=result.error_messages[:10],
            message=f"Enriched {result.enriched} / {limit} articles in {duration_ms / 1000:.1f}s",
        )
    finally:
        _news_enrich_running = False


# ---------------------------------------------------------------------------
# News: reset noise-blocked & error articles to low impact
# ---------------------------------------------------------------------------

class NewsResetNoiseResponse(BaseModel):
    noise_reset: int
    error_reset: int
    message: str


@router.post("/news/reset-noise", response_model=NewsResetNoiseResponse)
async def reset_noise_articles(
    _: None = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> NewsResetNoiseResponse:
    """
    Scan recently classified news articles and:
    1. Reset any article whose headline/summary matches the noise blocklist to low/noise_blocked.
    2. Reset any article whose impact_reason starts with "Classification error:" to low/general.

    This corrects articles that were misclassified before the noise blocklist was added,
    or that got stuck with a medium/general classification due to LLM API errors.
    """
    now = datetime.now(tz=timezone.utc)
    noise_reset = 0
    error_reset = 0

    # Fetch all medium/high articles classified by LLM (not manual overrides)
    rows = await db.execute(
        select(
            NewsArticle.id,
            NewsArticle.headline,
            NewsArticle.summary,
            NewsArticle.impact_reason,
        )
        .where(
            NewsArticle.impact_level.in_(["medium", "high"]),
            NewsArticle.classified_by.like("llm_%"),
        )
        .order_by(NewsArticle.published_at.desc())
        .limit(2000)
    )
    articles = rows.all()

    for article_id, headline, summary, impact_reason in articles:
        if is_noise(headline or "", summary):
            await db.execute(
                update(NewsArticle)
                .where(NewsArticle.id == article_id)
                .values(
                    impact_level="low",
                    impact_category="noise_blocked",
                    impact_reason="Blocked: matches noise blocklist (class action / law firm notice)",
                    keyword_score=0,
                    matched_categories=["noise_blocked"],
                    classified_by="keyword_only",
                    classified_at=now,
                )
            )
            noise_reset += 1
        elif impact_reason and impact_reason.startswith("Classification error:"):
            await db.execute(
                update(NewsArticle)
                .where(NewsArticle.id == article_id)
                .values(
                    impact_level="low",
                    impact_category="general",
                    impact_reason="Reclassified to low: original classification failed with API error",
                    classified_by="keyword_only",
                    classified_at=now,
                )
            )
            error_reset += 1

    await db.commit()

    return NewsResetNoiseResponse(
        noise_reset=noise_reset,
        error_reset=error_reset,
        message=f"Reset {noise_reset} noise articles and {error_reset} error articles to low impact.",
    )


# ---------------------------------------------------------------------------
# 39.48: News Classification Stats
# ---------------------------------------------------------------------------

class NewsClassificationStatsResponse(BaseModel):
    total_classified: int
    classified_today: int
    classified_this_week: int
    by_impact_level: dict[str, int]       # high/medium/low/unclassified
    by_classified_by: dict[str, int]      # keyword_only/llm_groq/manual/etc.
    awaiting_llm: int                     # keyword_score >= 3, impact_level IS NULL
    last_classified_at: str | None        # ISO timestamp of most recent classification


@router.get("/news/classification-stats", response_model=NewsClassificationStatsResponse)
@limiter.limit("120/minute")
async def get_news_classification_stats(
    request: Request,
    _: None = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> NewsClassificationStatsResponse:
    _ = request
    """
    Returns aggregated classification stats for the news_articles table.
    Used by the admin classification stats panel (Milestone 39.48).
    """
    now = datetime.now(tz=timezone.utc)
    today_start = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
    week_start = today_start - timedelta(days=7)

    # Total classified (has impact_level)
    total_classified: int = (await db.execute(
        select(func.count()).select_from(NewsArticle)
        .where(NewsArticle.impact_level.isnot(None))
    )).scalar_one()

    # Classified today
    classified_today: int = (await db.execute(
        select(func.count()).select_from(NewsArticle)
        .where(NewsArticle.classified_at >= today_start)
    )).scalar_one()

    # Classified this week
    classified_this_week: int = (await db.execute(
        select(func.count()).select_from(NewsArticle)
        .where(NewsArticle.classified_at >= week_start)
    )).scalar_one()

    # Breakdown by impact_level
    level_rows = (await db.execute(
        select(NewsArticle.impact_level, func.count().label("cnt"))
        .group_by(NewsArticle.impact_level)
    )).all()
    by_impact_level: dict[str, int] = {}
    for row in level_rows:
        key = row[0] if row[0] is not None else "unclassified"
        by_impact_level[key] = row[1]

    # Breakdown by classified_by
    classif_rows = (await db.execute(
        select(NewsArticle.classified_by, func.count().label("cnt"))
        .where(NewsArticle.classified_by.isnot(None))
        .group_by(NewsArticle.classified_by)
    )).all()
    by_classified_by: dict[str, int] = {row[0]: row[1] for row in classif_rows}

    # Articles awaiting LLM (passed keyword filter but not yet classified)
    awaiting_llm: int = (await db.execute(
        select(func.count()).select_from(NewsArticle)
        .where(
            NewsArticle.keyword_score >= 3,
            NewsArticle.impact_level.is_(None),
        )
    )).scalar_one()

    # Most recent classification timestamp
    last_ts = (await db.execute(
        select(func.max(NewsArticle.classified_at))
    )).scalar_one()
    last_classified_at = last_ts.isoformat() if last_ts else None

    return NewsClassificationStatsResponse(
        total_classified=total_classified,
        classified_today=classified_today,
        classified_this_week=classified_this_week,
        by_impact_level=by_impact_level,
        by_classified_by=by_classified_by,
        awaiting_llm=awaiting_llm,
        last_classified_at=last_classified_at,
    )


# ---------------------------------------------------------------------------
# 39.49: Manual Override + Reclassify
# ---------------------------------------------------------------------------

_VALID_OVERRIDE_LEVELS = {"high", "medium", "low"}


class NewsOverrideRequest(BaseModel):
    article_id: int = Field(..., ge=1)
    impact_level: str = Field(..., max_length=20)
    impact_category: str | None = Field(default=None, max_length=50)
    reason: str | None = Field(default=None, max_length=500)


class NewsOverrideResponse(BaseModel):
    article_id: int
    message: str


class NewsReclassifyResponse(BaseModel):
    article_id: int
    message: str


@router.post("/news/override", response_model=NewsOverrideResponse)
async def override_news_classification(
    body: NewsOverrideRequest,
    _: None = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> NewsOverrideResponse:
    """
    Manually set the impact_level (and optionally category/reason) for a
    news article. Sets classified_by = 'manual'. (Milestone 39.49)
    """
    if body.impact_level not in _VALID_OVERRIDE_LEVELS:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid impact_level '{body.impact_level}'. Must be high, medium, or low.",
        )
    values: dict = {
        "impact_level": body.impact_level,
        "classified_by": "manual",
        "classified_at": datetime.now(tz=timezone.utc),
    }
    if body.impact_category is not None:
        values["impact_category"] = body.impact_category
    if body.reason is not None:
        values["impact_reason"] = body.reason

    result = await db.execute(
        update(NewsArticle).where(NewsArticle.id == body.article_id).values(**values)
    )
    await db.commit()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail=f"Article id={body.article_id} not found.")
    return NewsOverrideResponse(
        article_id=body.article_id,
        message=f"Article {body.article_id} manually set to '{body.impact_level}'.",
    )


@router.post("/news/reclassify/{article_id}", response_model=NewsReclassifyResponse)
async def reclassify_news_article(
    article_id: int,
    _: None = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> NewsReclassifyResponse:
    """
    Re-queue a news article for LLM classification by resetting impact_level
    and classified_by to NULL. The article will be picked up on the next
    classification job run (every 5 min). (Milestone 39.49)
    """
    result = await db.execute(
        update(NewsArticle)
        .where(NewsArticle.id == article_id)
        .values(
            impact_level=None,
            impact_category=None,
            impact_reason=None,
            expected_price_move=None,
            classified_by=None,
            classified_at=None,
        )
    )
    await db.commit()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail=f"Article id={article_id} not found.")
    return NewsReclassifyResponse(
        article_id=article_id,
        message=f"Article {article_id} re-queued for LLM classification.",
    )


# ---------------------------------------------------------------------------
# 39.50: Classification Audit Log
# ---------------------------------------------------------------------------

class NewsAuditItem(BaseModel):
    id: int
    headline: str
    source_url: str
    source_name: str | None
    published_at: str | None
    impact_level: str | None
    impact_category: str | None
    impact_reason: str | None
    expected_price_move: str | None
    classified_by: str | None
    classified_at: str | None
    keyword_score: int | None
    matched_categories: list[str]


class NewsAuditResponse(BaseModel):
    total: int
    items: list[NewsAuditItem]


@router.get("/news/classification-audit", response_model=NewsAuditResponse)
@limiter.limit("120/minute")
async def get_news_classification_audit(
    request: Request,
    _: None = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(50, ge=1, le=200, description="Number of articles per page."),
    offset: int = Query(0, ge=0, description="Number of articles to skip (for pagination)."),
    impact: str | None = Query(None, description="Filter by impact level: high, medium, low."),
    classified_by: str | None = Query(None, description="Filter by classified_by value."),
    search: str | None = Query(None, description="Search headline text (case-insensitive substring)."),
) -> NewsAuditResponse:
    _ = request
    """
    Returns classified news articles for audit and LLM accuracy review.
    Supports pagination (limit/offset) and headline text search.
    Filterable by impact_level and classified_by. (Milestone 39.50)
    """
    conditions = [NewsArticle.classified_at.isnot(None)]
    if impact:
        conditions.append(NewsArticle.impact_level == impact.lower().strip())
    if classified_by:
        conditions.append(NewsArticle.classified_by == classified_by.strip())
    if search:
        conditions.append(NewsArticle.headline.ilike(f"%{search.strip()}%"))

    total: int = (await db.execute(
        select(func.count()).select_from(NewsArticle).where(*conditions)
    )).scalar_one()

    rows = (await db.execute(
        select(NewsArticle)
        .where(*conditions)
        .order_by(NewsArticle.classified_at.desc())
        .offset(offset)
        .limit(limit)
    )).scalars().all()

    items = [
        NewsAuditItem(
            id=art.id,
            headline=art.headline,
            source_url=art.source_url,
            source_name=art.source_name,
            published_at=art.published_at.isoformat() if art.published_at else None,
            impact_level=art.impact_level,
            impact_category=art.impact_category,
            impact_reason=art.impact_reason,
            expected_price_move=art.expected_price_move,
            classified_by=art.classified_by,
            classified_at=art.classified_at.isoformat() if art.classified_at else None,
            keyword_score=art.keyword_score,
            matched_categories=list(art.matched_categories or []),
        )
        for art in rows
    ]

    return NewsAuditResponse(total=total, items=items)


# ---------------------------------------------------------------------------
# SEC Filing Classification -- manual trigger
# ---------------------------------------------------------------------------

class SecFilingCategoryDetail(BaseModel):
    category: str
    count: int
    sample_symbols: list[str]


class SecFilingClassifyResponse(BaseModel):
    symbols_processed: int
    filings_fetched: int
    filings_classified: int
    filings_skipped_existing: int
    high: int
    medium: int
    low: int
    errors: int
    error_messages: list[str]
    skipped_no_fmp_key: bool
    skipped_no_llm_key: bool
    # Sorted by count desc; only categories with count > 0
    category_breakdown: list[SecFilingCategoryDetail]
    message: str


@router.post("/sec-filings/classify", response_model=SecFilingClassifyResponse)
async def trigger_sec_filing_classify(
    lookback_days: int = 30,
    _: None = Depends(require_admin),
) -> SecFilingClassifyResponse:
    """
    Run the SEC filing classification job once: fetch recent 8-K and 424B5 filings
    for all DB symbols and classify them. Blocks until complete (may take a while).
    Returns 409 if already running, 503 if FMP_API_KEY is not configured.
    """
    global _sec_filing_classify_running
    if _sec_filing_classify_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="SEC filing classification is already running.",
        )
    if not (settings.fmp_api_key or "").strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="FMP_API_KEY is not configured.",
        )
    _sec_filing_classify_running = True
    t0 = _time.monotonic()
    try:
        result = await classify_recent_sec_filings(lookback_days=lookback_days)
        message_parts = [
            f"Processed {result.symbols_processed} symbols",
            f"fetched={result.filings_fetched}",
            f"classified={result.filings_classified}",
            f"skipped={result.filings_skipped_existing}",
            f"high={result.high}",
            f"medium={result.medium}",
            f"low={result.low}",
        ]
        if result.errors:
            message_parts.append(f"{result.errors} errors")
        category_breakdown = [
            SecFilingCategoryDetail(
                category=cat,
                count=cnt,
                sample_symbols=result.category_samples.get(cat, []),
            )
            for cat, cnt in sorted(result.category_counts.items(), key=lambda x: -x[1])
        ]
        await job_log.record(
            "sec_filings_classify", "manual",
            "error" if result.errors else "ok",
            {
                "symbols": result.symbols_processed,
                "fetched": result.filings_fetched,
                "classified": result.filings_classified,
                "skipped_existing": result.filings_skipped_existing,
                "high": result.high,
                "medium": result.medium,
                "low": result.low,
                "errors": result.errors,
            },
            duration_ms=int((_time.monotonic() - t0) * 1000),
            error_message=result.error_messages[0] if result.error_messages else None,
        )
        return SecFilingClassifyResponse(
            symbols_processed=result.symbols_processed,
            filings_fetched=result.filings_fetched,
            filings_classified=result.filings_classified,
            filings_skipped_existing=result.filings_skipped_existing,
            high=result.high,
            medium=result.medium,
            low=result.low,
            errors=result.errors,
            error_messages=result.error_messages[:20],
            skipped_no_fmp_key=result.skipped_no_fmp_key,
            skipped_no_llm_key=result.skipped_no_llm_key,
            category_breakdown=category_breakdown,
            message=" | ".join(message_parts),
        )
    finally:
        _sec_filing_classify_running = False


# ---------------------------------------------------------------------------
# SEC Filings: backfill ai_summary for existing high/medium classifications
# ---------------------------------------------------------------------------

@router.post("/sec-filings/enrich-summaries", response_model=EnrichSummariesResponse)
async def trigger_sec_enrich_summaries(
    limit: int = Query(default=20, ge=1, le=200),
    _: None = Depends(require_admin),
) -> EnrichSummariesResponse:
    """
    Backfill ai_summary, trader_action, and expected_price_move on the latest
    ``limit`` high/medium SEC filing classifications that have ai_summary IS NULL.
    Blocks until complete. Returns 409 if already running.
    """
    global _sec_enrich_running
    if _sec_enrich_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="SEC summary enrichment is already running.",
        )
    if not (settings.llm_api_key or "").strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LLM_API_KEY is not configured.",
        )
    _sec_enrich_running = True
    t0 = _time.monotonic()
    try:
        result = await enrich_sec_summaries(limit=limit)
        duration_ms = int((_time.monotonic() - t0) * 1000)
        await job_log.record(
            "sec_enrich_summaries", "manual",
            "error" if result.errors else "ok",
            {"enriched": result.enriched, "skipped": result.skipped, "errors": result.errors},
            duration_ms=duration_ms,
            error_message=result.error_messages[0] if result.error_messages else None,
        )
        return EnrichSummariesResponse(
            enriched=result.enriched,
            skipped=result.skipped,
            errors=result.errors,
            duration_ms=duration_ms,
            error_messages=result.error_messages[:10],
            message=f"Enriched {result.enriched} / {limit} filings in {duration_ms / 1000:.1f}s",
        )
    finally:
        _sec_enrich_running = False


# ---------------------------------------------------------------------------
# CIK mapping sync
# ---------------------------------------------------------------------------

class SyncCikMappingsResponse(BaseModel):
    tickers_in_sec_file: int
    symbols_checked: int
    symbols_updated: int
    symbols_already_set: int
    symbols_not_found: int
    errors: list[str]
    message: str


@router.post("/sync-cik-mappings", response_model=SyncCikMappingsResponse)
async def trigger_sync_cik_mappings(
    _: None = Depends(require_admin),
) -> SyncCikMappingsResponse:
    """
    Download SEC company_tickers.json and update securities.cik for all matched symbols.

    Safe to run multiple times — updates are idempotent. Returns 409 if already running.
    """
    global _sync_cik_running
    if _sync_cik_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="CIK sync is already running.",
        )
    _sync_cik_running = True
    t0 = _time.monotonic()
    try:
        result = await sync_cik_mappings()
        duration_ms = int((_time.monotonic() - t0) * 1000)
        await job_log.record(
            "sync_cik_mappings", "manual",
            "error" if result.errors else "ok",
            {
                "sec_tickers": result.tickers_in_sec_file,
                "checked": result.symbols_checked,
                "updated": result.symbols_updated,
                "already_set": result.symbols_already_set,
                "not_found": result.symbols_not_found,
                "errors": len(result.errors),
            },
            duration_ms=duration_ms,
            error_message=result.errors[0] if result.errors else None,
        )
        return SyncCikMappingsResponse(
            tickers_in_sec_file=result.tickers_in_sec_file,
            symbols_checked=result.symbols_checked,
            symbols_updated=result.symbols_updated,
            symbols_already_set=result.symbols_already_set,
            symbols_not_found=result.symbols_not_found,
            errors=result.errors[:20],
            message=(
                f"Updated {result.symbols_updated} CIK(s) from {result.tickers_in_sec_file} SEC tickers "
                f"in {duration_ms / 1000:.1f}s"
            ),
        )
    finally:
        _sync_cik_running = False


# ---------------------------------------------------------------------------
# SEC Filing: classification stats, manual override, audit log
# (mirrors the equivalent news classification tools)
# ---------------------------------------------------------------------------

class SecFilingClassificationStatsResponse(BaseModel):
    total_classified: int
    classified_today: int
    classified_this_week: int
    by_impact_level: dict[str, int]
    by_classified_by: dict[str, int]
    by_form_type: dict[str, int]
    last_classified_at: str | None


@router.get("/sec-filings/classification-stats", response_model=SecFilingClassificationStatsResponse)
@limiter.limit("120/minute")
async def get_sec_filing_classification_stats(
    request: Request,
    _: None = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> SecFilingClassificationStatsResponse:
    _ = request
    """
    Aggregated classification metrics for sec_filing_classifications table.
    """
    from models.sec_filing_classification import SecFilingClassification

    now = datetime.now(tz=timezone.utc)
    today_start = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
    week_start = today_start - timedelta(days=7)

    total_classified: int = (await db.execute(
        select(func.count()).select_from(SecFilingClassification)
        .where(SecFilingClassification.impact_level.isnot(None))
    )).scalar_one()

    classified_today: int = (await db.execute(
        select(func.count()).select_from(SecFilingClassification)
        .where(SecFilingClassification.classified_at >= today_start)
    )).scalar_one()

    classified_this_week: int = (await db.execute(
        select(func.count()).select_from(SecFilingClassification)
        .where(SecFilingClassification.classified_at >= week_start)
    )).scalar_one()

    level_rows = (await db.execute(
        select(SecFilingClassification.impact_level, func.count().label("cnt"))
        .group_by(SecFilingClassification.impact_level)
    )).all()
    by_impact_level: dict[str, int] = {
        (r[0] if r[0] is not None else "unclassified"): r[1] for r in level_rows
    }

    classif_rows = (await db.execute(
        select(SecFilingClassification.classified_by, func.count().label("cnt"))
        .where(SecFilingClassification.classified_by.isnot(None))
        .group_by(SecFilingClassification.classified_by)
    )).all()
    by_classified_by: dict[str, int] = {r[0]: r[1] for r in classif_rows}

    form_rows = (await db.execute(
        select(SecFilingClassification.form_type, func.count().label("cnt"))
        .where(SecFilingClassification.form_type.isnot(None))
        .group_by(SecFilingClassification.form_type)
    )).all()
    by_form_type: dict[str, int] = {r[0]: r[1] for r in form_rows}

    last_ts = (await db.execute(
        select(func.max(SecFilingClassification.classified_at))
    )).scalar_one()
    last_classified_at = last_ts.isoformat() if last_ts else None

    return SecFilingClassificationStatsResponse(
        total_classified=total_classified,
        classified_today=classified_today,
        classified_this_week=classified_this_week,
        by_impact_level=by_impact_level,
        by_classified_by=by_classified_by,
        by_form_type=by_form_type,
        last_classified_at=last_classified_at,
    )


_VALID_SEC_OVERRIDE_LEVELS = {"high", "medium", "low"}


class SecFilingOverrideRequest(BaseModel):
    filing_id: int = Field(..., ge=1)
    impact_level: str = Field(..., max_length=20)
    impact_category: str | None = Field(default=None, max_length=50)
    reason: str | None = Field(default=None, max_length=500)


class SecFilingOverrideResponse(BaseModel):
    filing_id: int
    message: str


class SecFilingReclassifyResponse(BaseModel):
    filing_id: int
    message: str


@router.post("/sec-filings/override", response_model=SecFilingOverrideResponse)
async def override_sec_filing_classification(
    body: SecFilingOverrideRequest,
    _: None = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> SecFilingOverrideResponse:
    """
    Manually set the impact_level (and optionally category/reason) for a
    SEC filing classification row. Sets classified_by = 'manual'.
    """
    from models.sec_filing_classification import SecFilingClassification

    if body.impact_level not in _VALID_SEC_OVERRIDE_LEVELS:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid impact_level '{body.impact_level}'. Must be high, medium, or low.",
        )
    values: dict = {
        "impact_level": body.impact_level,
        "classified_by": "manual",
        "classified_at": datetime.now(tz=timezone.utc),
    }
    if body.impact_category is not None:
        values["impact_category"] = body.impact_category
    if body.reason is not None:
        values["impact_reason"] = body.reason

    result = await db.execute(
        update(SecFilingClassification)
        .where(SecFilingClassification.id == body.filing_id)
        .values(**values)
    )
    await db.commit()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail=f"Filing id={body.filing_id} not found.")
    return SecFilingOverrideResponse(
        filing_id=body.filing_id,
        message=f"Filing {body.filing_id} manually set to '{body.impact_level}'.",
    )


@router.post("/sec-filings/reclassify/{filing_id}", response_model=SecFilingReclassifyResponse)
async def reclassify_sec_filing(
    filing_id: int,
    _: None = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> SecFilingReclassifyResponse:
    """
    Delete the classification row so the filing is re-processed on the next
    scheduled run (every 30 min during market hours). The filing URL is removed
    from known_urls so the classifier fetches and re-classifies it fresh.
    """
    from models.sec_filing_classification import SecFilingClassification
    from sqlalchemy import delete

    result = await db.execute(
        delete(SecFilingClassification).where(SecFilingClassification.id == filing_id)
    )
    await db.commit()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail=f"Filing id={filing_id} not found.")
    return SecFilingReclassifyResponse(
        filing_id=filing_id,
        message=f"Filing {filing_id} deleted — will be re-classified on next scheduler run.",
    )


class SecFilingAuditItem(BaseModel):
    id: int
    symbol: str
    form_type: str | None
    filing_date: str | None
    filing_url: str
    impact_level: str | None
    impact_category: str | None
    impact_reason: str | None
    expected_price_move: str | None
    classified_by: str | None
    classified_at: str | None
    matched_8k_items: list[str]
    affected_preferred_tickers: list[str]


class SecFilingAuditResponse(BaseModel):
    total: int
    items: list[SecFilingAuditItem]


@router.get("/sec-filings/classification-audit", response_model=SecFilingAuditResponse)
@limiter.limit("120/minute")
async def get_sec_filing_classification_audit(
    request: Request,
    _: None = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, description="Number of rows to skip (for pagination)."),
    impact: str | None = Query(None, description="Filter by impact level."),
    classified_by: str | None = Query(None, description="Filter by classified_by value."),
    form_type: str | None = Query(None, description="Filter by form type (e.g. 8-K, 424B5)."),
    search: str | None = Query(None, description="Filter by symbol (case-insensitive substring)."),
) -> SecFilingAuditResponse:
    _ = request
    """
    Classified SEC filings for audit and accuracy review.
    Supports pagination (limit/offset) and symbol search.
    Filterable by impact_level, classified_by, and form_type.
    """
    from models.sec_filing_classification import SecFilingClassification

    conditions = [SecFilingClassification.classified_at.isnot(None)]
    if impact:
        conditions.append(SecFilingClassification.impact_level == impact.lower().strip())
    if classified_by:
        conditions.append(SecFilingClassification.classified_by == classified_by.strip())
    if form_type:
        conditions.append(SecFilingClassification.form_type == form_type.strip().upper())
    if search:
        conditions.append(SecFilingClassification.symbol.ilike(f"%{search.strip().upper()}%"))

    total: int = (await db.execute(
        select(func.count()).select_from(SecFilingClassification).where(*conditions)
    )).scalar_one()

    rows = (await db.execute(
        select(SecFilingClassification)
        .where(*conditions)
        .order_by(SecFilingClassification.classified_at.desc())
        .offset(offset)
        .limit(limit)
    )).scalars().all()

    items = [
        SecFilingAuditItem(
            id=f.id,
            symbol=f.symbol,
            form_type=f.form_type,
            filing_date=f.filing_date,
            filing_url=f.filing_url,
            impact_level=f.impact_level,
            impact_category=f.impact_category,
            impact_reason=f.impact_reason,
            expected_price_move=f.expected_price_move,
            classified_by=f.classified_by,
            classified_at=f.classified_at.isoformat() if f.classified_at else None,
            matched_8k_items=list(f.matched_8k_items or []),
            affected_preferred_tickers=list(f.affected_preferred_tickers or []),
        )
        for f in rows
    ]

    return SecFilingAuditResponse(total=total, items=items)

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
        result = await fetch_and_store_etf_holdings_snapshot(
            etf_symbol=symbol,
            bypass_circuit_breaker=True,
        )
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


# ---------------------------------------------------------------------------
# Prices Fetch — manual trigger for fetch_prices job
# ---------------------------------------------------------------------------

class PricesFetchResponse(BaseModel):
    requested_symbols: int
    fetched_quotes: int
    inserted_prices: int
    updated_prices: int
    stored_quotes: int
    missing_count: int
    yahoo_fetched: int
    error_count: int
    recalculation_symbols: int
    message: str


@router.post("/prices/fetch", response_model=PricesFetchResponse)
async def trigger_prices_fetch(
    _: None = Depends(require_admin),
) -> PricesFetchResponse:
    """
    Fetch latest prices for all securities and upsert into the prices table.
    Also triggers CY recalculation. Blocks until complete; 409 if already running.
    """
    global _prices_fetch_running
    if _prices_fetch_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Prices fetch is already running.",
        )
    _prices_fetch_running = True
    t0 = _time.monotonic()
    try:
        result = await fetch_and_store_prices_for_universe()
        await job_log.record(
            "price_fetch", "manual",
            "error" if result.errors else "ok",
            {
                "requested": result.requested_symbols,
                "fetched": result.fetched_quotes,
                "stored": result.stored_quotes,
                "inserted": result.inserted_prices,
                "updated": result.updated_prices,
                "missing": len(result.missing_symbols),
                "yahoo_fetched": result.yahoo_fetched,
                "recalculated": result.recalculation_symbols,
                "errors": len(result.errors),
            },
            duration_ms=int((_time.monotonic() - t0) * 1000),
            error_message=result.errors[0] if result.errors else None,
        )
        return PricesFetchResponse(
            requested_symbols=result.requested_symbols,
            fetched_quotes=result.fetched_quotes,
            inserted_prices=result.inserted_prices,
            updated_prices=result.updated_prices,
            stored_quotes=result.stored_quotes,
            missing_count=len(result.missing_symbols),
            yahoo_fetched=result.yahoo_fetched,
            error_count=len(result.errors),
            recalculation_symbols=result.recalculation_symbols,
            message=(
                f"Fetched {result.fetched_quotes} quotes, "
                f"stored {result.stored_quotes} "
                f"(new={result.inserted_prices}, updated={result.updated_prices}), "
                f"missing={len(result.missing_symbols)}, yahoo_fetched={result.yahoo_fetched}, "
                f"errors={len(result.errors)}"
            ),
        )
    finally:
        _prices_fetch_running = False


# ---------------------------------------------------------------------------
# Dividends Fetch (daily) — manual trigger
# ---------------------------------------------------------------------------

class DividendsFetchResponse(BaseModel):
    requested_symbols: int
    processed_symbols: int
    failed_symbols: int
    empty_symbols: int
    inserted_rows: int
    updated_rows: int
    recalculation_symbols: int
    error_count: int
    message: str


@router.post("/dividends/fetch", response_model=DividendsFetchResponse)
async def trigger_dividends_fetch(
    _: None = Depends(require_admin),
) -> DividendsFetchResponse:
    """
    Run the daily dividends fetch job: fetch recent dividend history for every
    symbol and upsert to the dividends table. Triggers CY recalculation for
    changed symbols. Blocks until complete; 409 if already running.
    """
    global _dividends_fetch_running
    if _dividends_fetch_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Dividends fetch is already running.",
        )
    _dividends_fetch_running = True
    t0 = _time.monotonic()
    try:
        result = await fetch_and_store_dividends_daily()
        await job_log.record(
            "dividend_fetch", "manual",
            "error" if result.errors else "ok",
            {
                "requested": result.requested_symbols,
                "processed": result.processed_symbols,
                "inserted": result.inserted_rows,
                "updated": result.updated_rows,
                "failed": result.failed_symbols,
                "empty": result.empty_symbols,
                "recalculated": result.recalculation_symbols,
                "errors": len(result.errors) if result.errors else 0,
            },
            duration_ms=int((_time.monotonic() - t0) * 1000),
            error_message=result.errors[0] if result.errors else None,
        )
        return DividendsFetchResponse(
            requested_symbols=result.requested_symbols,
            processed_symbols=result.processed_symbols,
            failed_symbols=result.failed_symbols,
            empty_symbols=result.empty_symbols,
            inserted_rows=result.inserted_rows,
            updated_rows=result.updated_rows,
            recalculation_symbols=result.recalculation_symbols,
            error_count=len(result.errors) if result.errors else 0,
            message=(
                f"Processed {result.processed_symbols}/{result.requested_symbols} symbols, "
                f"inserted={result.inserted_rows}, updated={result.updated_rows}, "
                f"recalculated={result.recalculation_symbols}"
            ),
        )
    finally:
        _dividends_fetch_running = False


# ---------------------------------------------------------------------------
# Dividends Backfill — manual full history backfill
# ---------------------------------------------------------------------------

class DividendsBackfillResponse(BaseModel):
    requested_symbols: int
    processed_symbols: int
    failed_symbols: int
    empty_symbols: int
    inserted_rows: int
    updated_rows: int
    error_count: int
    message: str


@router.post("/dividends/backfill", response_model=DividendsBackfillResponse)
async def trigger_dividends_backfill(
    _: None = Depends(require_admin),
) -> DividendsBackfillResponse:
    """
    Run a full dividend history backfill from FMP for all symbols. Use this to
    initially populate or repair the dividends table. Blocks until complete;
    409 if already running.
    """
    global _dividends_backfill_running
    if _dividends_backfill_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Dividends backfill is already running.",
        )
    _dividends_backfill_running = True
    t0 = _time.monotonic()
    try:
        result = await backfill_dividend_history()
        await job_log.record(
            "dividend_backfill", "manual",
            "error" if result.errors else "ok",
            {
                "requested": result.requested_symbols,
                "processed": result.processed_symbols,
                "inserted": result.inserted_rows,
                "updated": result.updated_rows,
                "failed": len(result.failed_symbols),
                "empty": len(result.empty_symbols),
                "errors": len(result.errors),
            },
            duration_ms=int((_time.monotonic() - t0) * 1000),
            error_message=result.errors[0] if result.errors else None,
        )
        return DividendsBackfillResponse(
            requested_symbols=result.requested_symbols,
            processed_symbols=result.processed_symbols,
            failed_symbols=len(result.failed_symbols),
            empty_symbols=len(result.empty_symbols),
            inserted_rows=result.inserted_rows,
            updated_rows=result.updated_rows,
            error_count=len(result.errors),
            message=(
                f"Processed {result.processed_symbols}/{result.requested_symbols} symbols, "
                f"inserted={result.inserted_rows}, updated={result.updated_rows}, "
                f"failed={len(result.failed_symbols)}"
            ),
        )
    finally:
        _dividends_backfill_running = False


# ---------------------------------------------------------------------------
# Price History Backfill — 52-week OHLC history backfill
# ---------------------------------------------------------------------------

class PriceHistoryBackfillRequest(BaseModel):
    from_date: date | None = None  # YYYY-MM-DD; defaults to 52 weeks ago
    to_date: date | None = None    # YYYY-MM-DD; defaults to today


class PriceHistoryBackfillResponse(BaseModel):
    requested_symbols: int
    processed_symbols: int
    failed_symbols: int
    empty_symbols: int
    inserted_rows: int
    updated_rows: int
    from_date: str
    to_date: str
    error_count: int
    message: str


@router.post("/price-history/backfill", response_model=PriceHistoryBackfillResponse)
async def trigger_price_history_backfill(
    body: PriceHistoryBackfillRequest,
    _: None = Depends(require_admin),
) -> PriceHistoryBackfillResponse:
    """
    Backfill 52-week (or custom range) daily OHLC history from FMP for all
    symbols. Blocks until complete; 409 if already running.
    """
    global _price_history_backfill_running
    if _price_history_backfill_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Price history backfill is already running.",
        )
    _price_history_backfill_running = True
    t0 = _time.monotonic()
    try:
        result = await backfill_price_history_52w(
            from_date=body.from_date.isoformat() if body.from_date else None,
            to_date=body.to_date.isoformat() if body.to_date else None,
        )
        await job_log.record(
            "price_history_backfill", "manual",
            "error" if result.errors else "ok",
            {
                "requested": result.requested_symbols,
                "processed": result.processed_symbols,
                "inserted": result.inserted_rows,
                "updated": result.updated_rows,
                "failed": len(result.failed_symbols),
                "from_date": result.from_date,
                "to_date": result.to_date,
                "errors": len(result.errors),
            },
            duration_ms=int((_time.monotonic() - t0) * 1000),
            error_message=result.errors[0] if result.errors else None,
        )
        return PriceHistoryBackfillResponse(
            requested_symbols=result.requested_symbols,
            processed_symbols=result.processed_symbols,
            failed_symbols=len(result.failed_symbols),
            empty_symbols=len(result.empty_symbols),
            inserted_rows=result.inserted_rows,
            updated_rows=result.updated_rows,
            from_date=result.from_date,
            to_date=result.to_date,
            error_count=len(result.errors),
            message=(
                f"Range {result.from_date} → {result.to_date}: "
                f"processed={result.processed_symbols}/{result.requested_symbols}, "
                f"inserted={result.inserted_rows}, updated={result.updated_rows}, "
                f"failed={len(result.failed_symbols)}"
            ),
        )
    finally:
        _price_history_backfill_running = False


# ---------------------------------------------------------------------------
# Benchmark Rates Fetch — FRED rates (SOFR, T5Y, T10Y)
# ---------------------------------------------------------------------------

class BenchmarksFetchResponse(BaseModel):
    inserted: int
    updated: int
    failed: int
    recalculation_symbols: int
    error_count: int
    rates: list[str]
    message: str


@router.post("/benchmarks/fetch", response_model=BenchmarksFetchResponse)
async def trigger_benchmarks_fetch(
    _: None = Depends(require_admin),
) -> BenchmarksFetchResponse:
    """
    Fetch SOFR, SOFR3M, TY5Y, and TY10Y rates from FRED and upsert into benchmark_rates.
    Also triggers CY recalculation for all floating-rate securities.
    Blocks until complete; 409 if already running.
    """
    global _benchmarks_fetch_running
    if _benchmarks_fetch_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Benchmark rates fetch is already running.",
        )
    _benchmarks_fetch_running = True
    t0 = _time.monotonic()
    try:
        result = await fetch_and_store_benchmark_rates()
        rate_summaries = [
            f"{obs.benchmark_type}={obs.rate_value} ({obs.rate_date})"
            for obs in result.fetched
        ]
        await job_log.record(
            "benchmarks_fetch", "manual",
            "error" if result.errors else "ok",
            {
                "rates_fetched": len(result.fetched),
                "inserted": result.inserted,
                "updated": result.updated,
                "failed": result.failed,
                "recalculated": result.recalculation_symbols,
                "errors": len(result.errors),
            },
            duration_ms=int((_time.monotonic() - t0) * 1000),
            error_message=result.errors[0] if result.errors else None,
        )
        return BenchmarksFetchResponse(
            inserted=result.inserted,
            updated=result.updated,
            failed=result.failed,
            recalculation_symbols=result.recalculation_symbols,
            error_count=len(result.errors),
            rates=rate_summaries,
            message=(
                f"Fetched {len(result.fetched)} rates "
                f"(inserted={result.inserted}, updated={result.updated}, failed={result.failed}), "
                f"recalculated {result.recalculation_symbols} floaters"
            ),
        )
    finally:
        _benchmarks_fetch_running = False


# ---------------------------------------------------------------------------
# News Scout — manual trigger for the publisher scout job
# ---------------------------------------------------------------------------

class NewsScoutResponse(BaseModel):
    symbols_queried: int
    articles_fetched: int
    sites_seen: int
    sites_classified: int
    sites_unclassified: int
    upserted: int
    error_count: int
    message: str


@router.post("/news/scout", response_model=NewsScoutResponse)
async def trigger_news_scout(
    _: None = Depends(require_admin),
) -> NewsScoutResponse:
    """
    Run the news publisher scout job once: fetch a large batch of FMP articles,
    tally publishers, and upsert into news_publisher_discoveries.
    Blocks until complete; 409 if already running.
    """
    global _news_scout_running
    if _news_scout_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="News scout is already running.",
        )
    _news_scout_running = True
    t0 = _time.monotonic()
    try:
        result = await scout_news_publishers()
        await job_log.record(
            "news_scout", "manual",
            "error" if result.errors else "ok",
            {
                "fetched": result.articles_fetched,
                "sites_seen": result.sites_seen,
                "classified": result.sites_classified,
                "unclassified": result.sites_unclassified,
                "upserted": result.upserted,
                "errors": len(result.errors),
            },
            duration_ms=int((_time.monotonic() - t0) * 1000),
            error_message=result.errors[0] if result.errors else None,
        )
        return NewsScoutResponse(
            symbols_queried=result.symbols_queried,
            articles_fetched=result.articles_fetched,
            sites_seen=result.sites_seen,
            sites_classified=result.sites_classified,
            sites_unclassified=result.sites_unclassified,
            upserted=result.upserted,
            error_count=len(result.errors),
            message=(
                f"Fetched {result.articles_fetched} articles, "
                f"sites={result.sites_seen} "
                f"(classified={result.sites_classified}, unclassified={result.sites_unclassified}), "
                f"upserted={result.upserted}"
            ),
        )
    finally:
        _news_scout_running = False


# ---------------------------------------------------------------------------
# CY Calculations — manual trigger for batch yield recalculation
# ---------------------------------------------------------------------------

class CalculationsRunRequest(BaseModel):
    symbols: list[Annotated[str, Field(max_length=20)]] | None = Field(
        default=None,
        max_length=100,
    )  # None = all securities


class CalculationsRunResponse(BaseModel):
    processed: int
    updated: int
    created: int
    skipped: int
    message: str


@router.post("/calculations/run", response_model=CalculationsRunResponse)
async def trigger_calculations_run(
    body: CalculationsRunRequest,
    _: None = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> CalculationsRunResponse:
    """
    Run batch CY (current yield) recalculation for all or specified securities.
    Computes CY FIXED (Annual Amount / Last Price) and stores in calculated_metrics.
    Blocks until complete; 409 if already running.
    """
    global _calculations_running
    if _calculations_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Calculations run is already in progress.",
        )
    _calculations_running = True
    t0 = _time.monotonic()
    try:
        result = await run_cy_batch(db, symbols=body.symbols)
        await db.commit()
        # Always clear all list + detail caches: symbol-specific runs used to only
        # delete keys for requested strings; a typo (e.g. JXNpA vs JXN.PR.A) left
        # stale Redis payloads with old calculated_metrics.
        invalidate_securities_cache(None)
        scope = f"{len(body.symbols)} symbol(s)" if body.symbols else "all securities"
        await job_log.record(
            "cy_calculations", "manual",
            "ok",
            {
                "scope": scope,
                "processed": result.get("processed", 0),
                "updated": result.get("updated", 0),
                "created": result.get("created", 0),
                "skipped": result.get("skipped", 0),
            },
            duration_ms=int((_time.monotonic() - t0) * 1000),
        )
        return CalculationsRunResponse(
            **result,
            message=(
                f"Ran CY calculations for {scope}: "
                f"processed={result['processed']}, updated={result['updated']}, "
                f"created={result['created']}, skipped={result['skipped']}"
            ),
        )
    finally:
        _calculations_running = False


# ---------------------------------------------------------------------------
# Earnings Fetch — manual trigger for the daily earnings calendar job
# ---------------------------------------------------------------------------

class EarningsFetchResponse(BaseModel):
    calendar_rows_fetched: int
    symbols_matched: int
    securities_updated: int
    eps_backfilled: int
    error_count: int
    message: str


@router.post("/earnings/fetch", response_model=EarningsFetchResponse)
async def trigger_earnings_fetch(
    _: None = Depends(require_admin),
) -> EarningsFetchResponse:
    """
    Run the daily earnings calendar fetch: pull upcoming earnings from FMP and
    update next_report_date / eps fields on matching securities.
    Blocks until complete; 409 if already running.
    """
    global _earnings_fetch_running
    if _earnings_fetch_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Earnings fetch is already running.",
        )
    _earnings_fetch_running = True
    t0 = _time.monotonic()
    try:
        result = await fetch_and_store_earnings()
        await job_log.record(
            "earnings_fetch", "manual",
            "error" if result.errors else "ok",
            {
                "calendar_rows": result.calendar_rows_fetched,
                "matched": result.symbols_matched,
                "updated": result.securities_updated,
                "eps_backfilled": result.eps_backfilled,
                "errors": len(result.errors),
            },
            duration_ms=int((_time.monotonic() - t0) * 1000),
            error_message=result.errors[0] if result.errors else None,
        )
        return EarningsFetchResponse(
            calendar_rows_fetched=result.calendar_rows_fetched,
            symbols_matched=result.symbols_matched,
            securities_updated=result.securities_updated,
            eps_backfilled=result.eps_backfilled,
            error_count=len(result.errors),
            message=(
                f"Fetched {result.calendar_rows_fetched} calendar rows, "
                f"matched={result.symbols_matched}, updated={result.securities_updated}, "
                f"eps_backfilled={result.eps_backfilled}"
            ),
        )
    finally:
        _earnings_fetch_running = False


# ---------------------------------------------------------------------------
# IPO Scraper — manual trigger + status for QOL IPO ingestion
# ---------------------------------------------------------------------------

from jobs.scrape_ipo_listings import scrape_ipo_listings as _scrape_ipo_listings  # noqa: E402

_ipo_scraper_running: bool = False


class IPOScrapeResponse(BaseModel):
    tickers_found: int
    new_tickers: int
    inserted: int
    skipped: int
    errors: list[str]
    new_symbols: list[str]
    message: str


class IPOScraperStatusResponse(BaseModel):
    is_running: bool
    has_credentials: bool
    last_run: dict | None = None


@router.post("/ipo-scraper/run", response_model=IPOScrapeResponse)
async def trigger_ipo_scraper(
    _: None = Depends(require_admin),
) -> IPOScrapeResponse:
    """
    Manually trigger the QOL IPO scraper: fetch the IPO list, scrape new
    security detail pages, and insert new records. Blocks until complete.
    Returns 409 if already running, 503 if QOL credentials are not configured.
    """
    global _ipo_scraper_running
    if _ipo_scraper_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="IPO scraper is already running.",
        )
    if not (settings.qol_username or "").strip() or not (settings.qol_password or "").strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="QOL credentials (QOL_USERNAME / QOL_PASSWORD) are not configured.",
        )
    _ipo_scraper_running = True
    t0 = _time.monotonic()
    try:
        result = await _scrape_ipo_listings()
        await job_log.record(
            "ipo_scrape", "manual",
            "error" if result.errors else "ok",
            {
                "tickers_found": result.tickers_found,
                "new_tickers": result.new_tickers,
                "inserted": result.inserted,
                "skipped": result.skipped,
                "errors": len(result.errors),
                "new_symbols": result.new_symbols,
            },
            duration_ms=int((_time.monotonic() - t0) * 1000),
            error_message=result.errors[0] if result.errors else None,
        )
        parts = [f"Found {result.tickers_found} tickers on IPO list"]
        if result.inserted:
            parts.append(f"inserted {result.inserted} new securities")
        else:
            parts.append("no new securities to insert")
        if result.errors:
            parts.append(f"{len(result.errors)} errors")
        return IPOScrapeResponse(
            tickers_found=result.tickers_found,
            new_tickers=result.new_tickers,
            inserted=result.inserted,
            skipped=result.skipped,
            errors=result.errors,
            new_symbols=result.new_symbols,
            message=" | ".join(parts),
        )
    finally:
        _ipo_scraper_running = False


@router.get("/ipo-scraper/status", response_model=IPOScraperStatusResponse)
async def get_ipo_scraper_status(
    _: None = Depends(require_admin),
) -> IPOScraperStatusResponse:
    """Return running status and last job log entry for the IPO scraper."""
    has_creds = bool(
        (settings.qol_username or "").strip()
        and (settings.qol_password or "").strip()
    )
    entries = await job_log.entries(job_name="ipo_scrape", limit=1)
    last_run = entries[0] if entries else None
    return IPOScraperStatusResponse(
        is_running=_ipo_scraper_running,
        has_credentials=has_creds,
        last_run=last_run,
    )


# ---------------------------------------------------------------------------
# Job Activity Log — persistent DB-backed log of all scheduled and manual job runs
# ---------------------------------------------------------------------------

@router.get("/job-log")
@limiter.limit("120/minute")
async def get_job_log(
    request: Request,
    job_name: str | None = Query(default=None),
    status: str | None = Query(default=None),
    from_date: str | None = Query(default=None, description="ISO 8601 datetime"),
    to_date: str | None = Query(default=None, description="ISO 8601 datetime"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: None = Depends(require_admin),
) -> list[dict]:
    _ = request
    """
    Return job run entries from the persistent activity log with optional filters.
    Supports filtering by job_name, status, and date range. Ordered newest-first.
    """
    from_dt = datetime.fromisoformat(from_date) if from_date else None
    to_dt = datetime.fromisoformat(to_date) if to_date else None
    return await job_log.entries(
        job_name=job_name,
        status=status,
        from_date=from_dt,
        to_date=to_dt,
        limit=limit,
        offset=offset,
    )


@router.get("/job-log/stats")
@limiter.limit("120/minute")
async def get_job_log_stats(
    request: Request,
    from_date: str | None = Query(default=None, description="ISO 8601 datetime"),
    to_date: str | None = Query(default=None, description="ISO 8601 datetime"),
    _: None = Depends(require_admin),
) -> dict:
    _ = request
    """
    Return aggregated job run counts grouped by job_name and status.
    Useful for a summary dashboard card.
    """
    from_dt = datetime.fromisoformat(from_date) if from_date else None
    to_dt = datetime.fromisoformat(to_date) if to_date else None
    return await job_log.stats(from_date=from_dt, to_date=to_dt)


@router.delete("/job-log")
async def clear_job_log(
    before_date: str | None = Query(default=None, description="ISO 8601 datetime — delete only entries before this date"),
    _: None = Depends(require_admin),
) -> dict:
    """
    Clear job log entries. If before_date is provided, only delete entries before that date.
    Otherwise clear all entries.
    """
    if before_date:
        before_dt = datetime.fromisoformat(before_date)
        deleted = await job_log.purge_old(
            days=0
        )  # purge_old uses relative offset; use direct delete for before_date
        # Direct approach: reuse purge_old logic via the model
        from sqlalchemy import delete as sa_delete
        from database import job_session_maker
        from models.job_log import JobLog as JobLogModel
        async with job_session_maker() as session:
            result = await session.execute(
                sa_delete(JobLogModel).where(JobLogModel.timestamp < before_dt)
            )
            await session.commit()
            deleted = result.rowcount
        return {"deleted": deleted, "before_date": before_date}
    else:
        await job_log.clear()
        return {"cleared": True}


# ---------------------------------------------------------------------------
# Scheduler Controls
# ---------------------------------------------------------------------------

class ScheduleUpdateRequest(BaseModel):
    cron_expression: str = Field(..., min_length=5, max_length=100)  # standard 5-field cron: "minute hour day month day_of_week"


class JobHealthStatus(BaseModel):
    job_id: str
    last_run_time: str | None
    last_status: str | None
    last_duration_ms: int | None
    next_scheduled_run: str | None
    consecutive_failures: int
    is_paused: bool
    timeout_seconds: float


class DataSourceFreshness(BaseModel):
    source: str
    is_fresh: bool
    last_updated: str | None
    threshold: str
    staleness_seconds: int | None
    details: str


class CircuitBreakerStatus(BaseModel):
    name: str
    state: str
    consecutive_failures: int
    last_failure_time: str | None


class SchedulerHealthResponse(BaseModel):
    status: str
    checked_at: str
    is_market_hours: bool
    jobs: list[JobHealthStatus]
    data_freshness: list[DataSourceFreshness]
    circuit_breakers: list[CircuitBreakerStatus]
    fallback_log_entries: int


_SCHEDULER_JOB_TO_LOG_NAME: dict[str, str] = {
    "fetch_prices_market_hours": "price_fetch",
    "fetch_dividends_daily": "dividend_fetch",
    "fetch_earnings_daily": "earnings_fetch",
    "fetch_news_5min": "news_fetch",
    "fetch_etf_holdings_daily": "etf_holdings_fetch",
    "dedupe_pff_etf_holdings_weekdays": "pff_holdings_dedupe",
    "scout_news_publishers_daily": "news_scout",
    "classify_news_5min": "news_classify",
    "classify_sec_filings_30min": "sec_filings_classify",
    "purge_job_logs_daily": "job_log_purge",
    "send_alert_emails_5min": "send_alert_emails",
    "send_price_alerts_5min": "send_price_alerts",
    "scrape_ipo_listings_daily": "ipo_scrape",
    "run_stocksorters_daily": "run_stocksorters",
    "run_stocksorters_market_hours": "run_stocksorters",
    "post_twitter_alerts": "post_twitter_alerts",
    "generate_pre_market_report": "generate_pre_market_report",
}

_CRITICAL_JOB_NAMES = {"price_fetch", "dividend_fetch"}


async def _get_consecutive_failures(job_name: str) -> int:
    """Count consecutive error entries from most recent job_log rows for a job."""
    entries = await job_log.entries(job_name=job_name, limit=10)
    count = 0
    for entry in entries:
        if entry.get("status") == "error":
            count += 1
        else:
            break
    return count


def _determine_scheduler_health_status(
    jobs: list[JobHealthStatus],
    data_freshness: list[DataSourceFreshness],
    circuit_breakers: list[CircuitBreakerStatus],
) -> str:
    if any(circuit.state == "open" for circuit in circuit_breakers):
        return "unhealthy"
    if any(
        job.consecutive_failures > 0
        and _SCHEDULER_JOB_TO_LOG_NAME.get(job.job_id, job.job_id) in _CRITICAL_JOB_NAMES
        for job in jobs
    ):
        return "unhealthy"

    has_job_errors = any(job.last_status == "error" for job in jobs if job.last_status is not None)
    has_stale_data = any(not check.is_fresh for check in data_freshness)
    has_non_closed_circuit = any(circuit.state != "closed" for circuit in circuit_breakers)
    if has_job_errors or has_stale_data or has_non_closed_circuit:
        return "degraded"
    return "healthy"


def _count_fallback_log_entries(fallback_path: Path | None = None) -> int:
    fallback_path = fallback_path or (
        Path(__file__).resolve().parent.parent / "logs" / "job_log_fallback.jsonl"
    )
    if not fallback_path.exists():
        return 0
    with fallback_path.open("r", encoding="utf-8") as fh:
        return sum(1 for _ in fh)


@router.get("/scheduler/health", response_model=SchedulerHealthResponse)
@limiter.limit("120/minute")
async def get_scheduler_health(
    request: Request,
    _: None = Depends(require_admin),
) -> SchedulerHealthResponse:
    _ = request
    from jobs.scheduler import _JOB_TIMEOUTS, get_scheduler

    scheduler = get_scheduler()
    if scheduler is None:
        raise HTTPException(status_code=503, detail="Scheduler is not running.")

    freshness_report = await check_data_freshness()
    freshness_rows = [
        DataSourceFreshness(
            source=check.source,
            is_fresh=check.is_fresh,
            last_updated=check.last_updated.isoformat() if check.last_updated else None,
            threshold=check.threshold_description,
            staleness_seconds=check.staleness_seconds,
            details=check.details,
        )
        for check in freshness_report.checks
    ]
    for check in freshness_report.checks:
        if not check.is_fresh:
            logger.warning(
                "STALE DATA: %s - last updated %s (%s stale). Threshold: %s",
                check.source,
                check.last_updated.isoformat() if check.last_updated else "never",
                f"{check.staleness_seconds}s" if check.staleness_seconds is not None else "unknown",
                check.threshold_description,
            )

    circuit_raw = get_scraper_circuit_status()
    circuit_rows = [
        CircuitBreakerStatus(
            name=circuit_raw[key].get("name", key),
            state=circuit_raw[key].get("state", "closed"),
            consecutive_failures=int(circuit_raw[key].get("consecutive_failures", 0)),
            last_failure_time=circuit_raw[key].get("last_failure_time"),
        )
        for key in ("invesco", "first_trust")
    ]

    job_rows: list[JobHealthStatus] = []
    for job in scheduler.get_jobs():
        log_name = _SCHEDULER_JOB_TO_LOG_NAME.get(job.id, job.id)
        last_entries = await job_log.entries(job_name=log_name, limit=1)
        last_entry = last_entries[0] if last_entries else None
        job_rows.append(
            JobHealthStatus(
                job_id=job.id,
                last_run_time=last_entry["timestamp"] if last_entry else None,
                last_status=last_entry["status"] if last_entry else None,
                last_duration_ms=last_entry["duration_ms"] if last_entry else None,
                next_scheduled_run=job.next_run_time.isoformat() if job.next_run_time else None,
                consecutive_failures=await _get_consecutive_failures(log_name),
                is_paused=job.next_run_time is None,
                timeout_seconds=float(_JOB_TIMEOUTS.get(log_name, 600.0)),
            )
        )

    return SchedulerHealthResponse(
        status=_determine_scheduler_health_status(job_rows, freshness_rows, circuit_rows),
        checked_at=freshness_report.checked_at.isoformat(),
        is_market_hours=freshness_report.is_market_hours,
        jobs=job_rows,
        data_freshness=freshness_rows,
        circuit_breakers=circuit_rows,
        fallback_log_entries=_count_fallback_log_entries(),
    )


def _scheduler_job_to_dict(job) -> dict:
    """Convert an APScheduler Job object to a serialisable dict."""
    from apscheduler.triggers.cron import CronTrigger as _CronTrigger

    trigger = job.trigger
    cron_str: str | None = None
    if isinstance(trigger, _CronTrigger):
        fields = {f.name: str(f) for f in trigger.fields if not f.is_default}
        parts = [
            fields.get("minute", "*"),
            fields.get("hour", "*"),
            fields.get("day", "*"),
            fields.get("month", "*"),
            fields.get("day_of_week", "*"),
        ]
        cron_str = " ".join(parts)

    next_run = job.next_run_time
    return {
        "job_id": job.id,
        "job_name": job.name,
        "next_run_time": next_run.isoformat() if next_run else None,
        "cron_expression": cron_str,
        "status": "paused" if next_run is None else "active",
    }


@router.get("/scheduler/jobs")
@limiter.limit("120/minute")
async def list_scheduler_jobs(
    request: Request,
    _: None = Depends(require_admin),
) -> list[dict]:
    _ = request
    """List all registered scheduler jobs with their current state."""
    from jobs.scheduler import get_scheduler
    scheduler = get_scheduler()
    if scheduler is None:
        raise HTTPException(status_code=503, detail="Scheduler is not running.")
    return [_scheduler_job_to_dict(job) for job in scheduler.get_jobs()]


@router.post("/scheduler/jobs/{job_id}/pause")
async def pause_scheduler_job(
    job_id: str,
    _: None = Depends(require_admin),
) -> dict:
    """Pause a scheduler job and persist the override to DB."""
    from jobs.scheduler import get_scheduler
    from database import job_session_maker
    from models.scheduler_override import SchedulerOverride
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    scheduler = get_scheduler()
    if scheduler is None:
        raise HTTPException(status_code=503, detail="Scheduler is not running.")
    job = scheduler.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")

    scheduler.pause_job(job_id)

    async with job_session_maker() as session:
        stmt = (
            pg_insert(SchedulerOverride)
            .values(job_id=job_id, is_paused=True, updated_at=datetime.now(timezone.utc))
            .on_conflict_do_update(
                index_elements=["job_id"],
                set_={"is_paused": True, "updated_at": datetime.now(timezone.utc)},
            )
        )
        await session.execute(stmt)
        await session.commit()

    logger.info("Admin paused scheduler job: %s", job_id)
    return {"job_id": job_id, "status": "paused"}


@router.post("/scheduler/jobs/{job_id}/resume")
async def resume_scheduler_job(
    job_id: str,
    _: None = Depends(require_admin),
) -> dict:
    """Resume a paused scheduler job and update the DB override."""
    from jobs.scheduler import get_scheduler
    from database import job_session_maker
    from models.scheduler_override import SchedulerOverride
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    scheduler = get_scheduler()
    if scheduler is None:
        raise HTTPException(status_code=503, detail="Scheduler is not running.")
    job = scheduler.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")

    scheduler.resume_job(job_id)

    async with job_session_maker() as session:
        stmt = (
            pg_insert(SchedulerOverride)
            .values(job_id=job_id, is_paused=False, updated_at=datetime.now(timezone.utc))
            .on_conflict_do_update(
                index_elements=["job_id"],
                set_={"is_paused": False, "updated_at": datetime.now(timezone.utc)},
            )
        )
        await session.execute(stmt)
        await session.commit()

    logger.info("Admin resumed scheduler job: %s", job_id)
    return {"job_id": job_id, "status": "active"}


@router.post("/scheduler/jobs/{job_id}/trigger")
async def trigger_scheduler_job(
    job_id: str,
    _: None = Depends(require_admin),
) -> dict:
    """Trigger an immediate run of a scheduler job (fire-and-forget)."""
    from jobs.scheduler import get_scheduler

    scheduler = get_scheduler()
    if scheduler is None:
        raise HTTPException(status_code=503, detail="Scheduler is not running.")
    job = scheduler.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")

    scheduler.modify_job(job_id, next_run_time=datetime.now(timezone.utc))
    logger.info("Admin triggered immediate run of scheduler job: %s", job_id)
    return {"job_id": job_id, "triggered": True}


@router.put("/scheduler/jobs/{job_id}/schedule")
async def reschedule_job(
    job_id: str,
    body: ScheduleUpdateRequest,
    _: None = Depends(require_admin),
) -> dict:
    """
    Change the cron schedule for a job.
    Body: {"cron_expression": "minute hour day month day_of_week"}
    """
    from jobs.scheduler import get_scheduler
    from apscheduler.triggers.cron import CronTrigger as _CronTrigger
    from database import job_session_maker
    from models.scheduler_override import SchedulerOverride
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    scheduler = get_scheduler()
    if scheduler is None:
        raise HTTPException(status_code=503, detail="Scheduler is not running.")
    job = scheduler.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")

    parts = body.cron_expression.strip().split()
    if len(parts) != 5:
        raise HTTPException(
            status_code=400,
            detail="cron_expression must have exactly 5 fields: minute hour day month day_of_week",
        )
    minute, hour, day, month, day_of_week = parts
    try:
        new_trigger = _CronTrigger(
            minute=minute, hour=hour, day=day,
            month=month, day_of_week=day_of_week,
            timezone=None,  # keep scheduler's default timezone
        )
        scheduler.reschedule_job(job_id, trigger=new_trigger)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid cron expression: {exc}") from exc

    async with job_session_maker() as session:
        stmt = (
            pg_insert(SchedulerOverride)
            .values(
                job_id=job_id,
                cron_expression=body.cron_expression,
                updated_at=datetime.now(timezone.utc),
            )
            .on_conflict_do_update(
                index_elements=["job_id"],
                set_={
                    "cron_expression": body.cron_expression,
                    "updated_at": datetime.now(timezone.utc),
                },
            )
        )
        await session.execute(stmt)
        await session.commit()

    logger.info("Admin rescheduled job %s to: %s", job_id, body.cron_expression)
    updated_job = scheduler.get_job(job_id)
    return _scheduler_job_to_dict(updated_job) if updated_job else {"job_id": job_id, "rescheduled": True}


# ── User Management ─────────────────────────────────────────────────────────


class AdminUserSummary(BaseModel):
    id: int
    email: str
    display_name: str | None = None
    is_admin: bool
    subscription_tier: str
    stripe_customer_id: str | None = None
    stripe_subscription_id: str | None = None
    subscription_valid_until: str | None = None
    created_at: str
    last_login_at: str | None = None


class SubscriptionOverrideRequest(BaseModel):
    subscription_tier: str = Field(..., pattern="^(free|pro)$")
    subscription_valid_until: str | None = Field(
        default=None,
        description="ISO 8601 datetime or null for indefinite",
    )


class SubscriptionOverrideResponse(BaseModel):
    id: int
    email: str
    subscription_tier: str
    subscription_valid_until: str | None = None
    message: str


@router.get("/users", response_model=list[AdminUserSummary])
@limiter.limit("60/minute")
async def list_users(
    request: Request,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_admin),
    q: str | None = Query(default=None, description="Filter by email"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[AdminUserSummary]:
    """List all users with subscription info for admin management."""
    _ = request
    stmt = select(User).order_by(User.id)
    if q:
        stmt = stmt.where(User.email.ilike(f"%{q}%"))
    stmt = stmt.limit(limit).offset(offset)
    result = await db.execute(stmt)
    users = result.scalars().all()
    return [
        AdminUserSummary(
            id=u.id,
            email=u.email,
            display_name=u.display_name,
            is_admin=u.is_admin,
            subscription_tier=u.subscription_tier,
            stripe_customer_id=u.stripe_customer_id,
            stripe_subscription_id=u.stripe_subscription_id,
            subscription_valid_until=(
                u.subscription_valid_until.isoformat() if u.subscription_valid_until else None
            ),
            created_at=u.created_at.isoformat(),
            last_login_at=u.last_login_at.isoformat() if u.last_login_at else None,
        )
        for u in users
    ]


@router.put("/users/{user_id}/subscription", response_model=SubscriptionOverrideResponse)
async def override_user_subscription(
    user_id: int,
    body: SubscriptionOverrideRequest,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
) -> SubscriptionOverrideResponse:
    """Admin override: set a user's subscription tier and valid-until date."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    valid_until_dt: datetime | None = None
    if body.subscription_valid_until is not None:
        try:
            valid_until_dt = datetime.fromisoformat(body.subscription_valid_until)
            if valid_until_dt.tzinfo is None:
                valid_until_dt = valid_until_dt.replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise HTTPException(
                status_code=400, detail=f"Invalid datetime format: {exc}"
            ) from exc

    user.subscription_tier = body.subscription_tier
    user.subscription_valid_until = valid_until_dt

    logger.info(
        "Admin %s (%s) set user %s (%s) subscription: tier=%s, valid_until=%s",
        admin.id,
        admin.email,
        user.id,
        user.email,
        body.subscription_tier,
        body.subscription_valid_until,
    )

    return SubscriptionOverrideResponse(
        id=user.id,
        email=user.email,
        subscription_tier=user.subscription_tier,
        subscription_valid_until=(
            user.subscription_valid_until.isoformat() if user.subscription_valid_until else None
        ),
        message=f"User {user.email} subscription updated to {body.subscription_tier}",
    )


# ---------------------------------------------------------------------------
# Email log admin endpoints
# ---------------------------------------------------------------------------


class EmailLogItem(BaseModel):
    id: int
    user_id: int
    email_type: str
    event_id: str | None
    subject: str
    provider_message_id: str | None
    status: str
    error_message: str | None
    created_at: str


class EmailLogListResponse(BaseModel):
    items: list[EmailLogItem]
    total: int
    page: int
    page_size: int


class EmailLogStatsResponse(BaseModel):
    total_sent: int
    total_failed: int
    total_skipped: int
    by_type: dict[str, int]


@router.get("/email-log", response_model=EmailLogListResponse)
async def admin_email_log(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    email_type: str | None = Query(None),
    status_filter: str | None = Query(None, alias="status"),
    user_id: int | None = Query(None),
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Paginated email log with optional filters."""
    query = select(EmailLog).order_by(EmailLog.created_at.desc())
    count_query = select(func.count(EmailLog.id))

    if email_type:
        query = query.where(EmailLog.email_type == email_type)
        count_query = count_query.where(EmailLog.email_type == email_type)
    if status_filter:
        query = query.where(EmailLog.status == status_filter)
        count_query = count_query.where(EmailLog.status == status_filter)
    if user_id is not None:
        query = query.where(EmailLog.user_id == user_id)
        count_query = count_query.where(EmailLog.user_id == user_id)

    total = (await db.execute(count_query)).scalar() or 0
    rows = (await db.execute(query.offset((page - 1) * page_size).limit(page_size))).scalars().all()

    return EmailLogListResponse(
        items=[
            EmailLogItem(
                id=r.id,
                user_id=r.user_id,
                email_type=r.email_type,
                event_id=r.event_id,
                subject=r.subject,
                provider_message_id=r.provider_message_id,
                status=r.status,
                error_message=r.error_message,
                created_at=r.created_at.isoformat(),
            )
            for r in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/email-log/stats", response_model=EmailLogStatsResponse)
async def admin_email_log_stats(
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Aggregate email statistics."""
    status_counts = (
        await db.execute(
            select(EmailLog.status, func.count(EmailLog.id)).group_by(EmailLog.status)
        )
    ).all()
    status_map = {row[0]: row[1] for row in status_counts}

    type_counts = (
        await db.execute(
            select(EmailLog.email_type, func.count(EmailLog.id)).group_by(EmailLog.email_type)
        )
    ).all()
    type_map = {row[0]: row[1] for row in type_counts}

    return EmailLogStatsResponse(
        total_sent=status_map.get("sent", 0),
        total_failed=status_map.get("failed", 0),
        total_skipped=status_map.get("skipped", 0),
        by_type=type_map,
    )

