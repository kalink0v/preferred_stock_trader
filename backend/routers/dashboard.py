"""
Dashboard API router — Milestone 23.

Provides all endpoints needed by the homepage dashboard:
  GET /api/stocks/{symbol}          — 3-month OHLC candles + current quote (PFF/SPY/TLT)
  GET /api/securities/breadth       — advance/decline, highs/lows, SMA20, SMA200 (DB tickers only)
  GET /api/securities/top           — gainers / losers / unusual-volume (DB tickers only)
  GET /api/dividends/upcoming       — nearest ex-dividend events (DB tickers only)
  GET /api/calendar/earnings        — nearest earnings for DB parent companies
  GET /api/benchmarks               — current SOFR, SOFR3M, TY5Y, TY10Y, PRIME rates
  GET /api/economic-calendar        — upcoming macro events via FMP
"""

from __future__ import annotations

import logging
import os
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import case, distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_current_user
from database import get_db
from models.benchmark_rate import BenchmarkRate
from models.calculated_metric import CalculatedMetric
from models.dividend import Dividend
from models.etf_holding import EtfHolding
from models.price import Price
from models.price_history import PriceHistory
from models.security import Security
from models.user import User
from services.api_cache import get_api_cache
from services.etf_cash_filter import is_cash_equivalent
from services.fmp_service import FMPService, FMPServiceError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["dashboard"])

BENCHMARK_ORDER = ["SOFR", "SOFR3M", "TY5Y", "TY10Y", "PRIME"]
ECONOMIC_RELEVANT_KEYWORDS = {
    "fomc", "federal reserve", "fed", "cpi", "inflation", "payroll",
    "employment", "jobs", "jobless", "gdp", "pce", "treasury",
    "interest rate", "retail sales", "housing",
}

# FMP timestamps are normalized to UTC in fmp_service._to_datetime; users see US Eastern.
ECONOMIC_DISPLAY_TZ = ZoneInfo("America/New_York")


def _economic_datetime_to_ny(ev_date: datetime) -> datetime:
    """Interpret FMP datetimes as UTC when naive, then convert to US Eastern."""
    if ev_date.tzinfo is None:
        ev_date = ev_date.replace(tzinfo=timezone.utc)
    return ev_date.astimezone(ECONOMIC_DISPLAY_TZ)


def _economic_local_date(ev_date: datetime) -> date:
    return _economic_datetime_to_ny(ev_date).date()


def _economic_local_time_hhmm(ev_date: datetime) -> str:
    return _economic_datetime_to_ny(ev_date).strftime("%H:%M")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_fmp() -> FMPService | None:
    """Return an FMPService instance, or None if no API key is configured."""
    try:
        return FMPService()
    except FMPServiceError:
        return None


def _fmt_date(d: date | datetime | None) -> str | None:
    if d is None:
        return None
    if isinstance(d, datetime):
        return d.date().isoformat()
    return d.isoformat()


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------

class OHLCBar(BaseModel):
    date: str
    open: float | None
    high: float | None
    low: float | None
    close: float | None
    volume: int | None


class StockChartResponse(BaseModel):
    symbol: str
    company_name: str | None = None
    price: float | None
    change: float | None
    change_pct: float | None
    net_change: float | None = None
    candles: list[OHLCBar]
    # Fundamentals (populated for common stock page, None for homepage benchmark cards)
    market_cap: float | None = None
    pe_ratio: float | None = None
    eps: float | None = None
    dividend_yield: float | None = None    # percentage (e.g. 17.14 for 17.14%)
    dividend_per_share: float | None = None
    revenue_ttm: float | None = None
    net_income: float | None = None
    shares_outstanding: float | None = None
    high_52w: float | None = None
    low_52w: float | None = None
    beta: float | None = None
    book_value_per_share: float | None = None
    price_to_book: float | None = None
    return_on_equity: float | None = None  # fraction (e.g. 0.05 = 5%)
    net_profit_margin: float | None = None # fraction
    debt_to_equity: float | None = None
    sector: str | None = None
    industry: str | None = None
    exchange: str | None = None
    ipo_date: str | None = None
    website: str | None = None
    ceo: str | None = None
    employees: str | None = None
    description: str | None = None
    sparkline_30d: list[float] = []


class BreadthResponse(BaseModel):
    advance_decline: dict[str, int]
    new_highs_lows: dict[str, int]
    sma20: dict[str, int]
    sma200: dict[str, int]


class TopMoverItem(BaseModel):
    symbol: str
    company_name: str
    last: float | None
    change_pct: float | None
    volume: int | None
    avg_volume_10d: float | None
    volume_ratio: float | None


class UpcomingDividendItem(BaseModel):
    symbol: str
    company_name: str
    ex_date: str
    days_away: int
    amount: float | None
    cy: float | None


class EarningsItem(BaseModel):
    common_stock: str
    company_name: str | None
    report_date: str
    eps_estimated: float | None
    preferred_count: int
    sector: str | None


# Calendar page (Milestone 25): monthly events by date
class CalendarDividendEvent(BaseModel):
    symbol: str
    amount: float | None
    cy: float | None
    frequency: str | None  # e.g. "Quarterly", "Monthly"
    payment_date: str | None  # ISO "YYYY-MM-DD" or null


class CalendarDividendsResponse(BaseModel):
    year: int
    month: int
    events: dict[str, list[CalendarDividendEvent]]  # date "YYYY-MM-DD" -> list


class CalendarEarningsEvent(BaseModel):
    common_stock_symbol: str
    company_name: str | None          # cleaned (coupon/series suffix stripped)
    sector: str | None
    gics_industry: str | None
    next_eps_estimated: float | None
    last_eps: float | None            # most recent actual EPS
    eps_surprise: float | None        # last quarter's surprise %
    preferred_count: int
    preferred_symbols: list[str]


class CalendarEarningsResponse(BaseModel):
    year: int
    month: int
    events: dict[str, list[CalendarEarningsEvent]]  # date "YYYY-MM-DD" -> list


class BenchmarkRateItem(BaseModel):
    benchmark: str
    rate: float | None
    change: float | None


class EconomicEventItem(BaseModel):
    date: str | None
    time: str | None
    event: str
    country: str | None
    currency: str | None
    previous: float | None
    estimate: float | None
    actual: float | None
    change: float | None
    impact: str | None
    change_percentage: float | None


class CalendarEconomicEvent(BaseModel):
    time: str | None
    event: str
    country: str | None
    currency: str | None
    previous: float | None
    estimate: float | None
    actual: float | None
    change: float | None
    impact: str | None
    change_percentage: float | None


class CalendarEconomicResponse(BaseModel):
    year: int
    month: int
    events: dict[str, list[CalendarEconomicEvent]]


# ---------------------------------------------------------------------------
# GET /api/stocks/{symbol}  — benchmark candlestick charts
# ---------------------------------------------------------------------------

@router.get("/stocks/{symbol}", response_model=StockChartResponse)
async def get_stock_chart(
    symbol: str,
    full: bool = Query(False, description="Include fundamentals (company profile + income statement)"),
    db: AsyncSession = Depends(get_db),
) -> StockChartResponse:
    """
    Returns current price/change and 3-month daily OHLC candles for any symbol.
    Used by the homepage benchmark chart cards (PFF, SPY, TLT).
    Pass ?full=true to also include fundamentals (for the Common Stock page).
    Tries to use FMP API; falls back to price_history table if FMP is unavailable.
    """
    sym = symbol.strip().upper()
    cache = get_api_cache()
    cache_key = f"api:stock-chart:{sym}:full:{int(full)}"
    if not full:
        cached_payload = cache.get_json(cache_key)
        if isinstance(cached_payload, dict):
            return StockChartResponse.model_validate(cached_payload)

    today = date.today()
    from_date = (today - timedelta(days=100)).isoformat()  # ~3 months back (covers weekends)
    to_date = today.isoformat()

    fmp = _get_fmp()
    candles: list[OHLCBar] = []
    price: float | None = None
    change: float | None = None
    change_pct: float | None = None
    net_change: float | None = None

    if fmp is not None:
        try:
            bars = fmp.fetch_historical_prices(sym, from_date, to_date)
            bars_sorted = sorted(bars, key=lambda b: b.date)
            candles = [
                OHLCBar(
                    date=b.date.isoformat(),
                    open=b.open,
                    high=b.high,
                    low=b.low,
                    close=b.close,
                    volume=b.volume,
                )
                for b in bars_sorted
            ]
            if candles:
                last_bar = candles[-1]
                price = last_bar.close
                prev_bar = candles[-2] if len(candles) >= 2 else None
                if prev_bar and prev_bar.close and last_bar.close:
                    net_change = round(last_bar.close - prev_bar.close, 4)
                    change = net_change
                    change_pct = round((net_change / prev_bar.close) * 100, 4)
        except FMPServiceError as exc:
            logger.warning("FMP error fetching chart for %s: %s", sym, exc)

    # Fallback: check price_history table for a security with this symbol
    if not candles:
        result = await db.execute(
            select(Security.id).where(Security.symbol == sym)
        )
        sec_row = result.first()
        if sec_row:
            sec_id = sec_row[0]
            ph_result = await db.execute(
                select(PriceHistory)
                .where(
                    PriceHistory.security_id == sec_id,
                    PriceHistory.price_date >= today - timedelta(days=100),
                )
                .order_by(PriceHistory.price_date.asc())
            )
            rows = ph_result.scalars().all()
            candles = [
                OHLCBar(
                    date=r.price_date.isoformat(),
                    open=float(r.open) if r.open else None,
                    high=float(r.high) if r.high else None,
                    low=float(r.low) if r.low else None,
                    close=float(r.close) if r.close else None,
                    volume=r.volume,
                )
                for r in rows
            ]
            if candles:
                price = candles[-1].close
                prev = candles[-2] if len(candles) >= 2 else None
                if prev and prev.close and price:
                    net_change = round(price - prev.close, 4)
                    change = net_change
                    change_pct = round((net_change / prev.close) * 100, 4)

    # --- Fundamentals (only when ?full=true) ---
    company_name: str | None = None
    market_cap: float | None = None
    pe_ratio: float | None = None
    eps: float | None = None
    dividend_yield: float | None = None
    dividend_per_share: float | None = None
    revenue_ttm: float | None = None
    net_income: float | None = None
    shares_outstanding: float | None = None
    high_52w: float | None = None
    low_52w: float | None = None
    beta: float | None = None
    book_value_per_share: float | None = None
    price_to_book: float | None = None
    return_on_equity: float | None = None
    net_profit_margin: float | None = None
    debt_to_equity: float | None = None
    sector: str | None = None
    industry: str | None = None
    exchange: str | None = None
    ipo_date: str | None = None
    website: str | None = None
    ceo: str | None = None
    employees: str | None = None
    description: str | None = None
    sparkline_30d: list[float] = []
    _found_any_data = False  # track if FMP returned anything useful

    if full and fmp is not None:
        # 1. Fetch current quote for live price, net_change, change_pct, 52W range, market cap
        try:
            quote = fmp.fetch_latest_price(sym)
            _found_any_data = True
            if price is None:
                price = quote.price
            if net_change is None and quote.change is not None:
                net_change = quote.change
                change = net_change
            if change_pct is None and quote.change_pct is not None:
                change_pct = quote.change_pct
            if quote.market_cap is not None:
                market_cap = quote.market_cap
            if quote.year_high is not None:
                high_52w = quote.year_high
            if quote.year_low is not None:
                low_52w = quote.year_low
        except FMPServiceError as exc:
            logger.warning("FMP quote error for %s: %s", sym, exc)

        # 2. Fetch company profile for name, sector, industry, description, beta, 52W, extra fields
        try:
            raw_profile = fmp._request_json("/stable/profile", {"symbol": sym})
            profile_rows = fmp._as_list(raw_profile)
            if profile_rows:
                _found_any_data = True
                row = profile_rows[0]
                company_name = fmp._to_str_or_none(row.get("companyName") or row.get("name"))
                if market_cap is None:
                    market_cap = fmp._to_float(row.get("marketCap"))
                sector = fmp._to_str_or_none(row.get("sector"))
                industry = fmp._to_str_or_none(row.get("industry"))
                description = fmp._to_str_or_none(row.get("description"))
                beta = fmp._to_float(row.get("beta"))
                exchange = fmp._to_str_or_none(row.get("exchange") or row.get("exchangeFullName"))
                ipo_date = fmp._to_str_or_none(row.get("ipoDate"))
                website = fmp._to_str_or_none(row.get("website"))
                ceo = fmp._to_str_or_none(row.get("ceo"))
                employees = fmp._to_str_or_none(row.get("fullTimeEmployees"))
                # lastDividend from profile is the annual dividend cash amount
                last_div = fmp._to_float(row.get("lastDividend"))
                if last_div is not None and last_div > 0:
                    dividend_per_share = last_div
                    if price and price > 0:
                        dividend_yield = round(last_div / price * 100, 4)
                # 52W range fallback
                range_52w = fmp._to_str_or_none(row.get("range"))
                if range_52w and (high_52w is None or low_52w is None):
                    parts = range_52w.split("-")
                    if len(parts) == 2:
                        try:
                            low_52w = float(parts[0].strip())
                            high_52w = float(parts[1].strip())
                        except ValueError:
                            pass
        except FMPServiceError as exc:
            logger.warning("FMP profile error for %s: %s", sym, exc)

        # 3. Fetch financial ratios for PE, EPS, dividend yield (precise), P/B, ROE, margins, D/E
        try:
            ratios = fmp.fetch_financial_ratios(sym)
            _found_any_data = True
            if ratios.pe_ratio is not None:
                pe_ratio = ratios.pe_ratio
            if ratios.eps is not None:
                eps = ratios.eps
            # Ratios dividend_yield_pct is already a percentage — prefer over profile-derived
            if ratios.dividend_yield_pct is not None and ratios.dividend_yield_pct > 0:
                dividend_yield = round(ratios.dividend_yield_pct, 4)
            if ratios.dividend_per_share is not None and dividend_per_share is None:
                dividend_per_share = ratios.dividend_per_share
            if ratios.book_value_per_share is not None:
                book_value_per_share = ratios.book_value_per_share
            if ratios.price_to_book is not None:
                price_to_book = ratios.price_to_book
            if ratios.return_on_equity is not None:
                return_on_equity = ratios.return_on_equity
            if ratios.net_profit_margin is not None:
                net_profit_margin = ratios.net_profit_margin
            if ratios.debt_to_equity is not None:
                debt_to_equity = ratios.debt_to_equity
        except FMPServiceError as exc:
            logger.warning("FMP ratios error for %s: %s", sym, exc)

        # 4. Fetch income statement for TTM revenue, net income, EPS, shares outstanding
        try:
            income = fmp.fetch_income_statement(sym)
            _found_any_data = True
            revenue_ttm = income.revenue
            net_income = income.net_income
            if income.shares_outstanding is not None:
                shares_outstanding = income.shares_outstanding
            if eps is None and income.eps is not None:
                eps = income.eps
        except FMPServiceError as exc:
            logger.warning("FMP income statement error for %s: %s", sym, exc)

        # 5. Sparkline: last 30 close prices from candles
        sparkline_30d = [c.close for c in candles[-30:] if c.close is not None]

        # If we got zero data from FMP (invalid/unknown symbol), raise 404
        if not _found_any_data and not candles:
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail=f"Symbol '{sym}' not found.")

    response = StockChartResponse(
        symbol=sym,
        company_name=company_name,
        price=price,
        change=change,
        change_pct=change_pct,
        net_change=net_change,
        candles=candles,
        market_cap=market_cap,
        pe_ratio=pe_ratio,
        eps=eps,
        dividend_yield=dividend_yield,
        dividend_per_share=dividend_per_share,
        revenue_ttm=revenue_ttm,
        net_income=net_income,
        shares_outstanding=shares_outstanding,
        high_52w=high_52w,
        low_52w=low_52w,
        beta=beta,
        book_value_per_share=book_value_per_share,
        price_to_book=price_to_book,
        return_on_equity=return_on_equity,
        net_profit_margin=net_profit_margin,
        debt_to_equity=debt_to_equity,
        sector=sector,
        industry=industry,
        exchange=exchange,
        ipo_date=ipo_date,
        website=website,
        ceo=ceo,
        employees=employees,
        description=description,
        sparkline_30d=sparkline_30d,
    )
    if not full:
        cache.set_json(cache_key, response.model_dump(mode="json"), ttl_seconds=60)
    return response


# ---------------------------------------------------------------------------
# GET /api/securities/breadth  — market breadth (DB tickers only)
# ---------------------------------------------------------------------------

@router.get("/securities/breadth", response_model=BreadthResponse)
async def get_breadth(db: AsyncSession = Depends(get_db)) -> BreadthResponse:
    """
    Advance/Decline, New Highs/Lows, Above/Below SMA20, Above/Below SMA200.
    Counts are restricted to tickers that exist in our securities table.
    """
    # Advance / Decline via prices table
    ad_result = await db.execute(
        select(
            func.count().filter(Price.change_pct > 0).label("advancing"),
            func.count().filter(Price.change_pct < 0).label("declining"),
            func.count().filter(Price.change_pct == 0).label("unchanged"),
        ).select_from(Price)
        .join(Security, Security.id == Price.security_id)
    )
    ad_row = ad_result.first()
    advancing = int(ad_row.advancing) if ad_row else 0
    declining = int(ad_row.declining) if ad_row else 0
    unchanged = int(ad_row.unchanged) if ad_row else 0

    # New Highs / New Lows: last ≥ 98% of 52w high  /  last ≤ 102% of 52w low
    hl_result = await db.execute(
        select(
            func.count().filter(
                Price.last.isnot(None),
                Price.high_52w.isnot(None),
                Price.last >= Price.high_52w * 0.98,
            ).label("new_highs"),
            func.count().filter(
                Price.last.isnot(None),
                Price.low_52w.isnot(None),
                Price.low_52w > 0,
                Price.last <= Price.low_52w * 1.02,
            ).label("new_lows"),
        ).select_from(Price)
        .join(Security, Security.id == Price.security_id)
    )
    hl_row = hl_result.first()
    new_highs = int(hl_row.new_highs) if hl_row else 0
    new_lows = int(hl_row.new_lows) if hl_row else 0

    # SMA20 / SMA200 — computed on-the-fly from price_history
    # We compute them in SQL for efficiency using window functions via a subquery.
    # For each security, get the 200-day average from price_history.
    sma_query = """
        WITH ranked AS (
            SELECT
                security_id,
                close,
                ROW_NUMBER() OVER (PARTITION BY security_id ORDER BY price_date DESC) AS rn
            FROM price_history
            WHERE close IS NOT NULL
        ),
        sma20 AS (
            SELECT security_id, AVG(close) AS val
            FROM ranked WHERE rn <= 20
            GROUP BY security_id HAVING COUNT(*) >= 10
        ),
        sma200 AS (
            SELECT security_id, AVG(close) AS val
            FROM ranked WHERE rn <= 200
            GROUP BY security_id HAVING COUNT(*) >= 50
        )
        SELECT
            (SELECT COUNT(*) FROM prices p
             JOIN sma20 s ON s.security_id = p.security_id
             JOIN securities sec ON sec.id = p.security_id
             WHERE p.last > s.val) AS above_sma20,
            (SELECT COUNT(*) FROM prices p
             JOIN sma20 s ON s.security_id = p.security_id
             JOIN securities sec ON sec.id = p.security_id
             WHERE p.last <= s.val) AS below_sma20,
            (SELECT COUNT(*) FROM prices p
             JOIN sma200 s ON s.security_id = p.security_id
             JOIN securities sec ON sec.id = p.security_id
             WHERE p.last > s.val) AS above_sma200,
            (SELECT COUNT(*) FROM prices p
             JOIN sma200 s ON s.security_id = p.security_id
             JOIN securities sec ON sec.id = p.security_id
             WHERE p.last <= s.val) AS below_sma200
    """
    from sqlalchemy import text as sa_text
    sma_result = await db.execute(sa_text(sma_query))
    sma_row = sma_result.first()
    above_sma20 = int(sma_row.above_sma20 or 0) if sma_row else 0
    below_sma20 = int(sma_row.below_sma20 or 0) if sma_row else 0
    above_sma200 = int(sma_row.above_sma200 or 0) if sma_row else 0
    below_sma200 = int(sma_row.below_sma200 or 0) if sma_row else 0

    return BreadthResponse(
        advance_decline={"advancing": advancing, "declining": declining, "unchanged": unchanged},
        new_highs_lows={"new_highs": new_highs, "new_lows": new_lows},
        sma20={"above": above_sma20, "below": below_sma20},
        sma200={"above": above_sma200, "below": below_sma200},
    )


# ---------------------------------------------------------------------------
# GET /api/securities/top  — gainers / losers / unusual volume (DB only)
# ---------------------------------------------------------------------------

@router.get("/securities/top", response_model=list[TopMoverItem])
async def get_top_securities(
    category: str = Query("gainers", pattern="^(gainers|losers|unusual_volume)$"),
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
) -> list[TopMoverItem]:
    """
    Returns top gainers, losers, or unusual-volume securities from our DB.
    All data comes from the securities + prices tables (no external API calls).
    """
    stmt = (
        select(
            Security.symbol,
            Security.company_name,
            Price.last,
            Price.change_pct,
            Price.volume,
            Price.avg_volume_10d,
        )
        .join(Price, Price.security_id == Security.id)
        .where(Price.last.isnot(None))
    )

    if category == "gainers":
        stmt = stmt.where(Price.change_pct > 0).order_by(Price.change_pct.desc())
    elif category == "losers":
        stmt = stmt.where(Price.change_pct < 0).order_by(Price.change_pct.asc())
    else:  # unusual_volume
        stmt = (
            stmt.where(
                Price.avg_volume_10d.isnot(None),
                Price.avg_volume_10d > 0,
                Price.volume.isnot(None),
                Price.volume > Price.avg_volume_10d * 3,
            )
            .order_by((Price.volume / Price.avg_volume_10d).desc())
        )

    stmt = stmt.limit(limit)
    result = await db.execute(stmt)
    rows = result.all()

    items: list[TopMoverItem] = []
    for row in rows:
        vol = row.volume
        avg_vol = float(row.avg_volume_10d) if row.avg_volume_10d else None
        ratio = round(vol / avg_vol, 2) if (vol and avg_vol and avg_vol > 0) else None
        items.append(
            TopMoverItem(
                symbol=row.symbol,
                company_name=row.company_name,
                last=float(row.last) if row.last else None,
                change_pct=float(row.change_pct) if row.change_pct else None,
                volume=vol,
                avg_volume_10d=avg_vol,
                volume_ratio=ratio,
            )
        )
    return items


# ---------------------------------------------------------------------------
# GET /api/dividends/upcoming  — nearest ex-dividend events (DB only)
# ---------------------------------------------------------------------------

@router.get("/dividends/upcoming", response_model=list[UpcomingDividendItem])
async def get_upcoming_dividends(
    days_ahead: int = Query(30, ge=1, le=365),
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
) -> list[UpcomingDividendItem]:
    """
    Returns securities with upcoming ex-dividend dates within `days_ahead` days.
    Restricted to tickers in our securities table.
    """
    today = date.today()
    future = today + timedelta(days=days_ahead)

    stmt = (
        select(
            Security.symbol,
            Security.company_name,
            Dividend.ex_date,
            Dividend.amount,
            CalculatedMetric.cy,
        )
        .join(Dividend, Dividend.security_id == Security.id)
        .outerjoin(CalculatedMetric, CalculatedMetric.security_id == Security.id)
        .where(
            Dividend.ex_date >= today,
            Dividend.ex_date <= future,
        )
        .order_by(Dividend.ex_date.asc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    rows = result.all()

    items: list[UpcomingDividendItem] = []
    for row in rows:
        days_away = (row.ex_date - today).days
        items.append(
            UpcomingDividendItem(
                symbol=row.symbol,
                company_name=row.company_name,
                ex_date=row.ex_date.isoformat(),
                days_away=days_away,
                amount=float(row.amount) if row.amount else None,
                cy=float(row.cy) if row.cy else None,
            )
        )
    return items


# ---------------------------------------------------------------------------
# GET /api/calendar/dividends  — ex-dividend events for a calendar month (Milestone 25)
# ---------------------------------------------------------------------------

def _frequency_label(freq: int | None) -> str | None:
    if freq is None:
        return None
    return {1: "Annual", 2: "Semi-Annual", 4: "Quarterly", 12: "Monthly"}.get(freq, str(freq))


@router.get("/calendar/dividends", response_model=CalendarDividendsResponse)
async def get_calendar_dividends(
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: AsyncSession = Depends(get_db),
) -> CalendarDividendsResponse:
    """
    Returns all ex-dividend events in the given calendar month, keyed by date.
    Powers the Calendar page Dividend Calendar tab.
    """
    from calendar import monthrange
    first_day = date(year, month, 1)
    _, last_day_num = monthrange(year, month)
    last_day = date(year, month, last_day_num)

    stmt = (
        select(
            Dividend.ex_date,
            Dividend.payment_date,
            Security.symbol,
            Dividend.amount,
            CalculatedMetric.cy,
            Dividend.frequency,
        )
        .join(Security, Security.id == Dividend.security_id)
        .outerjoin(CalculatedMetric, (CalculatedMetric.security_id == Security.id))
        .where(
            Dividend.ex_date >= first_day,
            Dividend.ex_date <= last_day,
        )
        .order_by(Dividend.ex_date.asc(), Security.symbol.asc())
    )
    result = await db.execute(stmt)
    rows = result.all()

    events: dict[str, list[CalendarDividendEvent]] = {}
    for row in rows:
        d = row.ex_date.isoformat()
        if d not in events:
            events[d] = []
        events[d].append(
            CalendarDividendEvent(
                symbol=row.symbol,
                amount=float(row.amount) if row.amount is not None else None,
                cy=float(row.cy) if row.cy is not None else None,
                frequency=_frequency_label(row.frequency),
                payment_date=row.payment_date.isoformat() if row.payment_date is not None else None,
            )
        )

    return CalendarDividendsResponse(year=year, month=month, events=events)


# ---------------------------------------------------------------------------
# GET /api/calendar/earnings  — nearest earnings, DB parent companies only (dashboard)
# ---------------------------------------------------------------------------

@router.get("/calendar/earnings", response_model=list[EarningsItem])
async def get_upcoming_earnings(
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
) -> list[EarningsItem]:
    """
    Returns upcoming earnings for parent company commons that have at least one
    preferred/ETD/convertible in our securities database. Uses the
    `next_report_date` field on the securities rows (populated from FMP earnings data).
    Groups by common_stock_symbol and counts the number of preferred issues.
    """
    today = date.today()

    stmt = (
        select(
            Security.common_stock_symbol,
            func.min(Security.company_name).label("company_name"),
            func.min(Security.sector).label("sector"),
            Security.next_report_date,
            func.max(Security.next_eps_estimated).label("next_eps_estimated"),
            func.count(Security.id).label("preferred_count"),
        )
        .where(
            Security.common_stock_symbol.isnot(None),
            Security.next_report_date.isnot(None),
            Security.next_report_date >= today,
        )
        .group_by(
            Security.common_stock_symbol,
            Security.next_report_date,
        )
        .order_by(Security.next_report_date.asc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    rows = result.all()

    items: list[EarningsItem] = []
    for row in rows:
        items.append(
            EarningsItem(
                common_stock=row.common_stock_symbol,
                company_name=row.company_name,
                report_date=row.next_report_date.isoformat(),
                eps_estimated=float(row.next_eps_estimated) if row.next_eps_estimated else None,
                preferred_count=int(row.preferred_count),
                sector=row.sector,
            )
        )
    return items


# ---------------------------------------------------------------------------
# GET /api/calendar/earnings/month  — earnings by date for a calendar month (Milestone 25)
# ---------------------------------------------------------------------------

import re as _re

_COUPON_SUFFIX_RE = _re.compile(
    r"\s+\d[\d.]*\s*%.*$"          # " 9.00% Series A..."
    r"|\s+\d[\d.]*\s*\s.*(?:Senior|Subordinated|Notes|Series|Preferred|Mandatory|Units).*$",
    _re.IGNORECASE,
)


def _clean_company_name(raw: str | None) -> str | None:
    """Strip the coupon / series description appended to preferred stock company names."""
    if not raw:
        return raw
    cleaned = _COUPON_SUFFIX_RE.sub("", raw).strip().rstrip(",").strip()
    return cleaned or raw


def _actual_vs_estimate_change_percentage(
    actual: float | None,
    estimate: float | None,
) -> float | None:
    if actual is None or estimate is None or estimate == 0:
        return None
    return round(((actual - estimate) / abs(estimate)) * 100, 4)


def _actual_vs_estimate_change(
    actual: float | None,
    estimate: float | None,
    fallback_change: float | None,
) -> float | None:
    if actual is not None and estimate is not None:
        return round(actual - estimate, 4)
    return fallback_change


def _economic_country_priority(country: str | None) -> int:
    normalized = (country or "").strip().upper()
    return 0 if normalized in {"US", "USA"} else 1


def _economic_impact_priority(impact: str | None) -> int:
    return {
        "HIGH": 0,
        "MEDIUM": 1,
        "LOW": 2,
    }.get((impact or "").strip().upper(), 3)


def _to_calendar_economic_event(ev: Any) -> CalendarEconomicEvent:
    time_str = (
        _economic_local_time_hhmm(ev.date)
        if isinstance(ev.date, datetime)
        else None
    )
    return CalendarEconomicEvent(
        time=time_str,
        event=ev.event,
        country=ev.country,
        currency=ev.currency,
        previous=ev.previous,
        estimate=ev.estimate,
        actual=ev.actual,
        change=_actual_vs_estimate_change(ev.actual, ev.estimate, ev.change),
        impact=ev.impact,
        change_percentage=_actual_vs_estimate_change_percentage(ev.actual, ev.estimate),
    )


def _build_calendar_economic_response(
    events: list,
    *,
    year: int,
    month: int,
) -> CalendarEconomicResponse:
    events_by_date: dict[str, list[CalendarEconomicEvent]] = {}

    for ev in events:
        if ev.date is None:
            continue

        if isinstance(ev.date, datetime):
            ev_date = _economic_local_date(ev.date)
        else:
            ev_date = ev.date
        if ev_date.year != year or ev_date.month != month:
            continue

        date_str = ev_date.isoformat()
        items = events_by_date.setdefault(date_str, [])
        items.append(_to_calendar_economic_event(ev))

    for items in events_by_date.values():
        items.sort(
            key=lambda item: (
                _economic_country_priority(item.country),
                _economic_impact_priority(item.impact),
                item.time or "99:99",
                item.event.lower(),
            )
        )

    return CalendarEconomicResponse(year=year, month=month, events=dict(sorted(events_by_date.items())))


def _build_upcoming_economic_events(
    events: list,
    *,
    today: date,
    future_days: int = 60,
    limit: int = 20,
) -> list[EconomicEventItem]:
    future = today + timedelta(days=future_days)
    result: list[EconomicEventItem] = []

    for ev in events:
        if ev.date is None:
            continue

        if isinstance(ev.date, datetime):
            ev_date = _economic_local_date(ev.date)
        else:
            ev_date = ev.date
        if not (today <= ev_date <= future):
            continue

        country = (ev.country or "").upper()
        event_lower = ev.event.lower()
        if country not in ("", "US", "USA") and not any(
            keyword in event_lower for keyword in ECONOMIC_RELEVANT_KEYWORDS
        ):
            continue

        item = _to_calendar_economic_event(ev)
        result.append(
            EconomicEventItem(
                date=ev_date.isoformat(),
                time=item.time,
                event=item.event,
                country=item.country,
                currency=item.currency,
                previous=item.previous,
                estimate=item.estimate,
                actual=item.actual,
                change=item.change,
                impact=item.impact,
                change_percentage=item.change_percentage,
            )
        )

    result.sort(
        key=lambda item: (
            item.date or "",
            _economic_country_priority(item.country),
            _economic_impact_priority(item.impact),
            item.time or "99:99",
            item.event.lower(),
        )
    )
    return result[:limit]


@router.get("/calendar/earnings/month", response_model=CalendarEarningsResponse)
async def get_calendar_earnings_month(
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: AsyncSession = Depends(get_db),
) -> CalendarEarningsResponse:
    """
    Returns earnings events in the given calendar month, keyed by report date.
    Powers the Calendar page Earnings Calendar tab.
    """
    from calendar import monthrange
    first_day = date(year, month, 1)
    _, last_day_num = monthrange(year, month)
    last_day = date(year, month, last_day_num)

    stmt = (
        select(
            Security.symbol,
            Security.company_name,
            Security.common_stock_symbol,
            Security.next_report_date,
            Security.next_eps_estimated,
            Security.eps,
            Security.eps_surprise,
            Security.sector,
            Security.gics_industry,
        )
        .where(
            Security.common_stock_symbol.isnot(None),
            Security.next_report_date.isnot(None),
            Security.next_report_date >= first_day,
            Security.next_report_date <= last_day,
        )
        .order_by(Security.next_report_date.asc(), Security.common_stock_symbol.asc(), Security.symbol.asc())
    )
    result = await db.execute(stmt)
    rows = result.all()

    # Group by (report_date, common_stock_symbol)
    # key → {"company_name", "sector", "gics_industry", "next_eps_estimated",
    #         "last_eps", "eps_surprise", "symbols": [...]}
    groups: dict[tuple[date, str], dict] = {}

    for row in rows:
        key = (row.next_report_date, row.common_stock_symbol)
        if key not in groups:
            groups[key] = {
                "company_name": _clean_company_name(row.company_name),
                "sector": row.sector,
                "gics_industry": row.gics_industry,
                "next_eps_estimated": float(row.next_eps_estimated) if row.next_eps_estimated is not None else None,
                "last_eps": float(row.eps) if row.eps is not None else None,
                "eps_surprise": float(row.eps_surprise) if row.eps_surprise is not None else None,
                "symbols": [],
            }
        groups[key]["symbols"].append(row.symbol)

    events_by_date: dict[str, list[CalendarEarningsEvent]] = {}
    for (report_date, common_sym), g in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        date_str = report_date.isoformat()
        if date_str not in events_by_date:
            events_by_date[date_str] = []
        events_by_date[date_str].append(
            CalendarEarningsEvent(
                common_stock_symbol=common_sym,
                company_name=g["company_name"],
                sector=g["sector"],
                gics_industry=g["gics_industry"],
                next_eps_estimated=g["next_eps_estimated"],
                last_eps=g["last_eps"],
                eps_surprise=g["eps_surprise"],
                preferred_count=len(g["symbols"]),
                preferred_symbols=g["symbols"],
            )
        )

    return CalendarEarningsResponse(year=year, month=month, events=events_by_date)


# ---------------------------------------------------------------------------
# GET /api/benchmarks  — SOFR, SOFR3M, T5Y, T10Y, PRIME
# ---------------------------------------------------------------------------

@router.get("/benchmarks", response_model=list[BenchmarkRateItem])
async def get_benchmarks(db: AsyncSession = Depends(get_db)) -> list[BenchmarkRateItem]:
    """
    Returns the latest value for each tracked benchmark rate from our DB.
    Computes daily change by comparing the most recent two rows per benchmark.
    """
    # Get the two most recent rows per benchmark to compute change
    from sqlalchemy import text as sa_text
    query = sa_text("""
        SELECT DISTINCT ON (benchmark_type)
            benchmark_type,
            rate_value,
            LAG(rate_value) OVER (
                PARTITION BY benchmark_type ORDER BY rate_date ASC
            ) AS prev_value
        FROM benchmark_rates
        ORDER BY benchmark_type, rate_date DESC
    """)
    # Simpler approach: fetch latest + second-latest for each benchmark
    items: list[BenchmarkRateItem] = []
    for bt in BENCHMARK_ORDER:
        result = await db.execute(
            select(BenchmarkRate.rate_value, BenchmarkRate.rate_date)
            .where(BenchmarkRate.benchmark_type == bt)
            .order_by(BenchmarkRate.rate_date.desc())
            .limit(2)
        )
        rows = result.all()
        if not rows:
            items.append(BenchmarkRateItem(benchmark=bt, rate=None, change=None))
            continue
        current = float(rows[0].rate_value)
        prev = float(rows[1].rate_value) if len(rows) >= 2 else None
        change = round(current - prev, 4) if prev is not None else None
        items.append(BenchmarkRateItem(benchmark=bt, rate=current, change=change))
    return items


# ---------------------------------------------------------------------------
# GET /api/economic-calendar  — upcoming macro events via FMP
# ---------------------------------------------------------------------------

@router.get("/economic-calendar", response_model=list[EconomicEventItem])
async def get_economic_calendar() -> list[EconomicEventItem]:
    """
    Returns upcoming macro economic events (FOMC, CPI, Jobs, etc.).
    Proxies FMP's /stable/economic-calendar endpoint.
    Falls back to an empty list if FMP is unavailable.
    """
    cache = get_api_cache()
    cache_key = "api:economic-calendar:upcoming"
    cached_payload = cache.get_json(cache_key)
    if isinstance(cached_payload, list):
        return [EconomicEventItem.model_validate(item) for item in cached_payload]

    fmp = _get_fmp()
    if fmp is None:
        return []

    try:
        events = fmp.fetch_economic_calendar()
    except FMPServiceError as exc:
        logger.warning("FMP economic calendar error: %s", exc)
        return []

    result = _build_upcoming_economic_events(
        events,
        today=datetime.now(ECONOMIC_DISPLAY_TZ).date(),
        future_days=60,
        limit=20,
    )
    cache.set_json(
        cache_key,
        [item.model_dump(mode="json") for item in result],
        ttl_seconds=300,
    )
    return result


# ---------------------------------------------------------------------------
# GET /api/calendar/economic  — full economic calendar for Calendars page tab
# ---------------------------------------------------------------------------

@router.get("/calendar/economic", response_model=CalendarEconomicResponse)
async def get_calendar_economic(
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
) -> CalendarEconomicResponse:
    """
    Returns monthly macro economic events grouped by date.
    Powers the Calendars page Economic Calendar tab.
    Proxies FMP's /stable/economic-calendar endpoint.
    US events are sorted first within each day, then by impact and time.
    """
    cache = get_api_cache()
    cache_key = f"api:calendar:economic:{year}:{month}"
    cached_payload = cache.get_json(cache_key)
    if isinstance(cached_payload, dict):
        return CalendarEconomicResponse.model_validate(cached_payload)

    fmp = _get_fmp()
    if fmp is None:
        return CalendarEconomicResponse(year=year, month=month, events={})

    try:
        events = fmp.fetch_economic_calendar()
    except FMPServiceError as exc:
        logger.warning("FMP economic calendar error: %s", exc)
        return CalendarEconomicResponse(year=year, month=month, events={})

    response = _build_calendar_economic_response(events, year=year, month=month)
    cache.set_json(cache_key, response.model_dump(mode="json"), ttl_seconds=900)
    return response


# ---------------------------------------------------------------------------
# GET /api/dashboard/etf-flows-summary  — cross-ETF activity widget (free tier)
# ---------------------------------------------------------------------------

_TRACKED_ETF_SYMBOLS = (
    "PFF", "PGX", "FPE", "PGF", "VRP",
)

NET_FLOW_FLAT_THRESHOLD_USD = 50_000.0


class EtfFlowsMover(BaseModel):
    symbol: str
    company_name: str
    etf_symbol: str
    shares_delta: int
    direction: Literal["increased", "decreased"]


class EtfFlowsConsensus(BaseModel):
    symbol: str
    company_name: str
    accumulating_etfs: int
    reducing_etfs: int
    net_direction: Literal["accumulating", "reducing"]


class EtfFlowsNetActivity(BaseModel):
    added: int
    removed: int
    increased: int
    decreased: int
    increased_shares: int = 0
    decreased_shares: int = 0


class EtfFlowsCashRow(BaseModel):
    etf_symbol: str
    ticker: str
    name: str
    shares_delta: int
    direction: Literal["increased", "decreased"]


class EtfFlowsNetFlow(BaseModel):
    etf_symbol: str
    net_flow_usd: float
    accumulated_usd: float
    distributed_usd: float
    net_direction: Literal["net_buyer", "net_seller", "flat"]


class EtfFlowsSectorRotation(BaseModel):
    sector: str
    net_shares_delta: int
    net_flow_usd: float


class EtfFlowsSummaryResponse(BaseModel):
    report_date: str
    prev_date: str | None
    net_activity: EtfFlowsNetActivity
    top_movers: list[EtfFlowsMover]
    consensus: list[EtfFlowsConsensus]
    net_flows: list[EtfFlowsNetFlow] = []
    sector_rotation: list[EtfFlowsSectorRotation] = []
    cash_activity: list[EtfFlowsCashRow] = []


def _row_is_cash(entry: dict) -> bool:
    return is_cash_equivalent(
        security_id=entry.get("security_id"),
        raw_ticker=entry.get("raw_ticker"),
        raw_name=entry.get("raw_name"),
    )


@router.get("/dashboard/etf-flows-summary", response_model=EtfFlowsSummaryResponse)
async def get_etf_flows_summary(
    db: AsyncSession = Depends(get_db),
    _current_user: User = Depends(get_current_user),
    include_cash: bool = Query(False),
) -> EtfFlowsSummaryResponse:
    """
    Cross-ETF activity summary comparing the latest two snapshot dates.
    Shows aggregate adds/removes/increases/decreases, top movers, and consensus signals.
    Cash-equivalent rows are excluded from counts and consensus by default; pass
    include_cash=true to include them in headline stats and top movers.
    """
    empty = EtfFlowsSummaryResponse(
        report_date="",
        prev_date=None,
        net_activity=EtfFlowsNetActivity(added=0, removed=0, increased=0, decreased=0),
        top_movers=[],
        consensus=[],
        net_flows=[],
        sector_rotation=[],
        cash_activity=[],
    )

    # Find the two most recent snapshot dates across all tracked ETFs
    r = await db.execute(
        select(EtfHolding.snapshot_date)
        .where(EtfHolding.etf_symbol.in_(_TRACKED_ETF_SYMBOLS))
        .distinct()
        .order_by(EtfHolding.snapshot_date.desc())
        .limit(2)
    )
    dates = r.scalars().all()
    if not dates:
        return empty

    latest_date = dates[0]
    prev_date: date | None = dates[1] if len(dates) >= 2 else None

    report_date_str = latest_date.isoformat()
    prev_date_str = prev_date.isoformat() if prev_date else None

    if prev_date is None:
        return EtfFlowsSummaryResponse(
            report_date=report_date_str,
            prev_date=None,
            net_activity=EtfFlowsNetActivity(added=0, removed=0, increased=0, decreased=0),
            top_movers=[],
            consensus=[],
            net_flows=[],
            sector_rotation=[],
            cash_activity=[],
        )

    # For each ETF, fetch latest + prev snapshots and compute changes
    resolved_symbol = case(
        (Security.symbol.isnot(None), Security.symbol),
        else_=EtfHolding.raw_ticker,
    ).label("symbol")
    resolved_name = case(
        (Security.company_name.isnot(None), Security.company_name),
        else_=EtfHolding.raw_name,
    ).label("company_name")

    async def _fetch_snap(snap_date: date) -> dict[tuple[str, str], dict]:
        """Return {(etf_symbol, key): row dict} for a date."""
        r2 = await db.execute(
            select(
                EtfHolding.etf_symbol,
                EtfHolding.security_id,
                EtfHolding.raw_ticker,
                EtfHolding.raw_name,
                EtfHolding.shares,
                resolved_symbol,
                resolved_name,
                Security.sector,
            )
            .select_from(EtfHolding)
            .outerjoin(Security, Security.id == EtfHolding.security_id)
            .where(
                EtfHolding.etf_symbol.in_(_TRACKED_ETF_SYMBOLS),
                EtfHolding.snapshot_date == snap_date,
            )
        )
        out: dict[tuple[str, str], dict] = {}
        for row in r2.all():
            key_str = f"sid:{row.security_id}" if row.security_id is not None else f"raw:{row.raw_ticker}"
            out[(row.etf_symbol, key_str)] = {
                "symbol": row.symbol or "",
                "company_name": (row.company_name or "")[:50],
                "shares": row.shares,
                "security_id": row.security_id,
                "raw_ticker": row.raw_ticker,
                "raw_name": row.raw_name,
                "sector": row.sector,
            }
        return out

    snap_latest = await _fetch_snap(latest_date)
    snap_prev = await _fetch_snap(prev_date)

    all_keys = set(snap_latest) | set(snap_prev)

    added_count = removed_count = increased_count = decreased_count = 0
    increased_shares = decreased_shares = 0
    top_mover_pool: list[dict] = []
    cash_movers: list[dict] = []
    consensus_map: dict[str, dict] = {}

    for (etf_sym, key_str) in all_keys:
        a = snap_prev.get((etf_sym, key_str))
        b = snap_latest.get((etf_sym, key_str))

        display = b if b is not None else a
        assert display is not None
        sym = display["symbol"]
        cname = display["company_name"]
        cash = _row_is_cash(display)

        if a is None and b is not None:
            if include_cash or not cash:
                added_count += 1
            continue

        if b is None and a is not None:
            rem_cash = _row_is_cash(a)
            if include_cash or not rem_cash:
                removed_count += 1
            continue

        if a is not None and b is not None:
            shares_a = a["shares"] or 0
            shares_b = b["shares"] or 0
            delta = shares_b - shares_a
            if delta == 0:
                continue

            mover = {
                "symbol": sym,
                "company_name": cname,
                "etf_symbol": etf_sym,
                "shares_delta": delta,
                "direction": "increased" if delta > 0 else "decreased",
            }

            if cash:
                mover["raw_ticker"] = display.get("raw_ticker")
                cash_movers.append(mover)
                if include_cash:
                    if delta > 0:
                        increased_count += 1
                        increased_shares += delta
                    else:
                        decreased_count += 1
                        decreased_shares += abs(delta)
                    top_mover_pool.append(mover)
                continue

            if delta > 0:
                increased_count += 1
                increased_shares += delta
                top_mover_pool.append(mover)
                entry = consensus_map.setdefault(sym, {"company_name": cname, "accumulating_etfs": 0, "reducing_etfs": 0})
                entry["accumulating_etfs"] += 1
            else:
                decreased_count += 1
                decreased_shares += abs(delta)
                top_mover_pool.append(mover)
                entry = consensus_map.setdefault(sym, {"company_name": cname, "accumulating_etfs": 0, "reducing_etfs": 0})
                entry["reducing_etfs"] += 1

    # Top movers: preferred only unless include_cash (then cash rows compete for top 5)
    ranked = list(top_mover_pool)
    ranked.sort(key=lambda m: abs(m["shares_delta"]), reverse=True)
    top_movers = [
        EtfFlowsMover(
            symbol=m["symbol"],
            company_name=m["company_name"],
            etf_symbol=m["etf_symbol"],
            shares_delta=m["shares_delta"],
            direction=m["direction"],
        )
        for m in ranked[:5]
    ]

    # Consensus: securities where 2+ ETFs agree on direction (preferred-only aggregation above)
    consensus_items: list[EtfFlowsConsensus] = []
    for sym, entry in consensus_map.items():
        acc = entry["accumulating_etfs"]
        red = entry["reducing_etfs"]
        if acc >= 2 or red >= 2:
            net_dir: Literal["accumulating", "reducing"] = "accumulating" if acc >= red else "reducing"
            consensus_items.append(
                EtfFlowsConsensus(
                    symbol=sym,
                    company_name=entry["company_name"],
                    accumulating_etfs=acc,
                    reducing_etfs=red,
                    net_direction=net_dir,
                )
            )
    consensus_items.sort(key=lambda c: max(c.accumulating_etfs, c.reducing_etfs), reverse=True)
    consensus_items = consensus_items[:5]

    # Cash activity strip: top 5 cash rows by |delta|, regardless of include_cash
    cash_sorted = sorted(cash_movers, key=lambda m: abs(m["shares_delta"]), reverse=True)[:5]
    cash_activity = [
        EtfFlowsCashRow(
            etf_symbol=m["etf_symbol"],
            ticker=(m.get("raw_ticker") or "").strip() or "CASH",
            name=m["company_name"] or "",
            shares_delta=m["shares_delta"],
            direction=m["direction"],
        )
        for m in cash_sorted
    ]

    # Prices for dollar-weighted flows (matched securities only)
    security_ids = {
        entry["security_id"]
        for entry in snap_latest.values()
        if entry.get("security_id") is not None
    }
    price_map: dict[int, float] = {}
    if security_ids:
        pr = await db.execute(
            select(Price.security_id, Price.last).where(Price.security_id.in_(security_ids))
        )
        for prow in pr.all():
            sid = int(prow.security_id)
            last = prow.last
            price_map[sid] = float(last) if last is not None else 0.0

    net_flows: list[EtfFlowsNetFlow] = []
    for etf in _TRACKED_ETF_SYMBOLS:
        accumulated_usd = 0.0
        distributed_usd = 0.0
        for (etf_sym, key_str), b in snap_latest.items():
            if etf_sym != etf:
                continue
            a = snap_prev.get((etf_sym, key_str))
            if a is None or b is None:
                continue
            delta = (b["shares"] or 0) - (a["shares"] or 0)
            if delta == 0:
                continue
            if _row_is_cash(b):
                continue
            sid = b.get("security_id")
            price = price_map.get(sid, 0.0) if sid else 0.0
            if delta > 0:
                accumulated_usd += delta * price
            else:
                distributed_usd += abs(delta) * price
        net_flow_usd = accumulated_usd - distributed_usd
        if net_flow_usd > NET_FLOW_FLAT_THRESHOLD_USD:
            nd: Literal["net_buyer", "net_seller", "flat"] = "net_buyer"
        elif net_flow_usd < -NET_FLOW_FLAT_THRESHOLD_USD:
            nd = "net_seller"
        else:
            nd = "flat"
        net_flows.append(
            EtfFlowsNetFlow(
                etf_symbol=etf,
                net_flow_usd=net_flow_usd,
                accumulated_usd=accumulated_usd,
                distributed_usd=distributed_usd,
                net_direction=nd,
            )
        )

    # Sector rotation: preferred-only deltas summed across ETFs
    sector_share_deltas: dict[str, int] = defaultdict(int)
    sector_flow_usd: dict[str, float] = defaultdict(float)
    for (etf_sym, key_str) in all_keys:
        a = snap_prev.get((etf_sym, key_str))
        b = snap_latest.get((etf_sym, key_str))
        if a is None or b is None:
            continue
        delta = (b["shares"] or 0) - (a["shares"] or 0)
        if delta == 0:
            continue
        if _row_is_cash(b):
            continue
        sec_raw = b.get("sector")
        sec_label = (sec_raw or "Unknown").strip() or "Unknown"
        sector_share_deltas[sec_label] += delta
        sid = b.get("security_id")
        price = price_map.get(sid, 0.0) if sid else 0.0
        sector_flow_usd[sec_label] += delta * price

    sector_pairs = sorted(sector_share_deltas.items(), key=lambda kv: abs(kv[1]), reverse=True)[:5]
    sector_rotation = [
        EtfFlowsSectorRotation(
            sector=sec,
            net_shares_delta=sector_share_deltas[sec],
            net_flow_usd=sector_flow_usd[sec],
        )
        for sec, _ in sector_pairs
    ]

    return EtfFlowsSummaryResponse(
        report_date=report_date_str,
        prev_date=prev_date_str,
        net_activity=EtfFlowsNetActivity(
            added=added_count,
            removed=removed_count,
            increased=increased_count,
            decreased=decreased_count,
            increased_shares=increased_shares,
            decreased_shares=decreased_shares,
        ),
        top_movers=top_movers,
        consensus=consensus_items,
        net_flows=net_flows,
        sector_rotation=sector_rotation,
        cash_activity=cash_activity,
    )
