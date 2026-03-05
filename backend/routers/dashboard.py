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
from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.benchmark_rate import BenchmarkRate
from models.calculated_metric import CalculatedMetric
from models.dividend import Dividend
from models.price import Price
from models.price_history import PriceHistory
from models.security import Security
from services.fmp_service import FMPService, FMPServiceError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["dashboard"])

BENCHMARK_ORDER = ["SOFR", "SOFR3M", "TY5Y", "TY10Y", "PRIME"]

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
    price: float | None
    change: float | None
    change_pct: float | None
    candles: list[OHLCBar]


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
    previous: float | None
    estimate: float | None
    actual: float | None


# ---------------------------------------------------------------------------
# GET /api/stocks/{symbol}  — benchmark candlestick charts
# ---------------------------------------------------------------------------

@router.get("/stocks/{symbol}", response_model=StockChartResponse)
async def get_stock_chart(symbol: str, db: AsyncSession = Depends(get_db)) -> StockChartResponse:
    """
    Returns current price/change and 3-month daily OHLC candles for any symbol.
    Used by the homepage benchmark chart cards (PFF, SPY, TLT).
    Tries to use FMP API; falls back to price_history table if FMP is unavailable.
    """
    sym = symbol.strip().upper()
    today = date.today()
    from_date = (today - timedelta(days=100)).isoformat()  # ~3 months back (covers weekends)
    to_date = today.isoformat()

    fmp = _get_fmp()
    candles: list[OHLCBar] = []
    price: float | None = None
    change: float | None = None
    change_pct: float | None = None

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
                    change = round(last_bar.close - prev_bar.close, 4)
                    change_pct = round((change / prev_bar.close) * 100, 4)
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
                    change = round(price - prev.close, 4)
                    change_pct = round((change / prev.close) * 100, 4)

    return StockChartResponse(
        symbol=sym,
        price=price,
        change=change,
        change_pct=change_pct,
        candles=candles,
    )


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
    fmp = _get_fmp()
    if fmp is None:
        return []

    try:
        events = fmp.fetch_economic_calendar()
    except FMPServiceError as exc:
        logger.warning("FMP economic calendar error: %s", exc)
        return []

    today = datetime.now(timezone.utc).date()
    future = today + timedelta(days=60)
    relevant_keywords = {
        "fomc", "federal reserve", "fed", "cpi", "inflation", "payroll",
        "employment", "jobs", "jobless", "gdp", "pce", "treasury",
        "interest rate", "retail sales", "housing",
    }

    result: list[EconomicEventItem] = []
    for ev in events:
        if ev.date is None:
            continue
        ev_date = ev.date.date() if isinstance(ev.date, datetime) else ev.date
        if not (today <= ev_date <= future):
            continue
        # Filter to US events only or relevant event names
        country = (ev.country or "").upper()
        event_lower = ev.event.lower()
        if country not in ("", "US", "USA") and not any(k in event_lower for k in relevant_keywords):
            continue

        dt_str = ev.date.isoformat() if ev.date else None
        time_str: str | None = None
        date_str: str | None = None
        if ev.date:
            if isinstance(ev.date, datetime):
                date_str = ev.date.strftime("%Y-%m-%d")
                time_str = ev.date.strftime("%H:%M")
            else:
                date_str = ev.date.isoformat()

        result.append(
            EconomicEventItem(
                date=date_str,
                time=time_str,
                event=ev.event,
                country=ev.country,
                previous=ev.previous,
                estimate=ev.estimate,
                actual=ev.actual,
            )
        )

    result.sort(key=lambda e: (e.date or "", e.time or ""))
    return result[:20]
