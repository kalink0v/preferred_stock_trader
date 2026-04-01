"""
Securities API router.

Step 7.1: GET /api/securities - returns securities from the database.
Step 9.9: Pagination (page, limit, sort, order, search).
Step 10.7: Server-side filtering via filter param (AG Grid filter model JSON).
Step 29.1: GET /api/securities/{symbol} - single security detail.
Step 29.2: GET /api/securities/{symbol}/chart - OHLC price chart data with range param.
Step 29.3: GET /api/securities/{symbol}/ex-dividend-dates - ex-dates for chart markers.
"""

import json
import logging
import asyncio
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_optional_current_user
from database import get_db
from models.calculated_metric import CalculatedMetric
from models.credit_rating import CreditRating
from models.dividend import Dividend
from models.etf_holding import EtfHolding
from models.benchmark_rate import BenchmarkRate
from models.floating_rate_param import FloatingRateParam
from models.price import Price
from models.price_history import PriceHistory
from models.security import Security
from services.api_cache import (
    get_api_cache,
    securities_list_cache_key,
    security_detail_cache_key,
)
from services.fmp_service import FMPService, FMPServiceError
from services.grouping import grouping_expression_for_dimension
from services.yahoo_service import YahooFinanceService

# Step 20.6: 14 ETFs for ETF Holdings columns (shares)
ETF_SYMBOLS = [
    "PFF", "PGX", "FPE", "PGF", "VRP", "PSK", "PFXF", "PFFD",
    "EPRF", "PFFA", "PFFV", "PFFR", "SPFF", "PFLD",
]
ETF_HOLDING_COLUMNS = {f"etf_{s.lower()}" for s in ETF_SYMBOLS}

# Columns that belong to Price table (rest are Security)
PRICE_COLUMNS = {"last", "change_pct"}
# Columns from calculated_metrics
CALC_COLUMNS = {
    "cy",
    "accumulated_dividend",
    "last_stripped",
    "par_stripped_pct",
    "cy_stripped",
    "current_annual_amount",  # Step 20.2: Fundamentals (floaters)
    "years_since_ipo",  # Step 20.2: Fundamentals
    "ytc_simple",
    "ytc_xirr",
    "ytc30",
    "dividends_until_call",
    "years_until_call",
    "ytm_simple",
    "ytm_xirr",
    "dividends_until_maturity",
    "years_until_maturity",
    "yt30",
    "dividends_until_30",
    "ytw",
    "etf_volume_pct",  # Step 20.10: ETF % Volume (from calculated_metrics)
}
DIVIDEND_COLUMNS = {"ex_dividend", "days_to_ex_dividend", "dividend"}
# Step 20.3: Columns from floating_rate_params (Benchmark, Rate, Spread, Min/Max, ARRC, Pro Rata)
FLOAT_COLUMNS = {
    "benchmark_type",
    "benchmark_rate",
    "fixed_rate",
    "arrc_value",
    "min_rate",
    "max_rate",
    "pro_rata",  # maps to is_pro_rata in DB
}
# Step 20.4: Columns from credit_ratings (S&P, Moody's, Fitch with dates and outlook)
RATING_COLUMNS = {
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
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["securities"])
SECURITIES_CACHE_TTL_SECONDS = 60
SECURITIES_CACHE_CONTROL = "max-age=60, stale-while-revalidate=30"


def _get_fmp() -> "FMPService | None":
    try:
        return FMPService()
    except FMPServiceError:
        return None


async def _fetch_latest_benchmark_rates(db: AsyncSession) -> dict[str, float]:
    """Return the latest rate_value per benchmark_type from the benchmark_rates table."""
    result = await db.execute(
        select(BenchmarkRate).order_by(BenchmarkRate.rate_date.desc())
    )
    latest: dict[str, float] = {}
    for row in result.scalars().all():
        if row.benchmark_type not in latest:
            latest[row.benchmark_type] = float(row.rate_value)
    return latest


def _set_cache_headers(response: Response, cache_status: str) -> None:
    response.headers["Cache-Control"] = SECURITIES_CACHE_CONTROL
    response.headers["X-Cache"] = cache_status


def _normalize_securities_query_params(
    *,
    page: int,
    limit: int,
    sort: str,
    order: str,
    search: str | None,
    common_stock: str | None,
    sector: str | None,
    gics_industry: str | None,
    security_type: str | None,
    fi_type: str | None,
    rate_type: str | None,
    seniority: str | None,
    exchange: str | None,
    sp_rating_bucket: str | None,
    benchmark_type: str | None,
    filter_model: dict | None,
) -> dict[str, object]:
    params: dict[str, object] = {
        "page": page,
        "limit": limit,
        "sort": sort,
        "order": "desc" if order == "desc" else "asc",
    }
    optional_values = {
        "search": search.strip() if search and search.strip() else None,
        "common_stock": common_stock.strip().upper() if common_stock and common_stock.strip() else None,
        "sector": sector.strip() if sector and sector.strip() else None,
        "gics_industry": gics_industry.strip() if gics_industry and gics_industry.strip() else None,
        "security_type": security_type.strip() if security_type and security_type.strip() else None,
        "fi_type": fi_type.strip() if fi_type and fi_type.strip() else None,
        "rate_type": rate_type.strip() if rate_type and rate_type.strip() else None,
        "seniority": seniority.strip() if seniority and seniority.strip() else None,
        "exchange": exchange.strip() if exchange and exchange.strip() else None,
        "sp_rating_bucket": sp_rating_bucket.strip() if sp_rating_bucket and sp_rating_bucket.strip() else None,
        "benchmark_type": benchmark_type.strip() if benchmark_type and benchmark_type.strip() else None,
    }
    for key, value in optional_values.items():
        if value is not None:
            params[key] = value
    if filter_model:
        params["filter"] = filter_model
    return params


def _apply_group_dimension_filters(
    stmt,
    count_stmt,
    query_filters: dict[str, str | None],
):
    for dimension, raw_value in query_filters.items():
        cleaned_value = (raw_value or "").strip()
        if not cleaned_value:
            continue

        expr = grouping_expression_for_dimension(dimension)
        condition = func.upper(expr) == cleaned_value.upper()
        stmt = stmt.where(condition)
        count_stmt = count_stmt.where(condition)

    return stmt, count_stmt


def _compute_etf_volume_pct(
    etf_delta_values: list[object],
    daily_volume: int | float | None,
) -> float | None:
    """
    Compute ETF % Volume = sum(abs(delta shares across ETFs)) / daily volume * 100.
    """
    if daily_volume is None or float(daily_volume) <= 0:
        return None

    total_abs_delta = 0.0
    for raw in etf_delta_values:
        if raw is None:
            continue
        try:
            total_abs_delta += abs(float(raw))
        except (TypeError, ValueError):
            continue

    if total_abs_delta <= 0:
        return None
    return round((total_abs_delta / float(daily_volume)) * 100.0, 4)


def _parse_single_filter(col, fm: dict) -> list:
    """Parse a single filter (or combined conditions) into SQL conditions. Returns list of conditions."""
    conditions = []
    filter_type = fm.get("filterType")
    filter_val = fm.get("filter")
    filter_to = fm.get("filterTo")
    ftype = (fm.get("type") or "").lower()

    # AG Grid combined model: { filterType, operator, conditions: [...] }
    if "conditions" in fm:
        sub_conditions = []
        for cond in fm.get("conditions", []):
            sub_conditions.extend(_parse_single_filter(col, cond))
        if sub_conditions:
            op = fm.get("operator", "AND")
            if op == "OR":
                conditions.append(or_(*sub_conditions))
            else:
                conditions.append(and_(*sub_conditions))
        return conditions

    if col is None:
        return conditions

    if filter_type == "text" and filter_val:
        val = str(filter_val).strip()
        if not val:
            return conditions
        if ftype == "contains":
            conditions.append(col.ilike(f"%{val}%"))
        elif ftype == "equals":
            conditions.append(col == val)
        elif ftype in ("startswith", "starts with"):
            conditions.append(col.ilike(f"{val}%"))
        elif ftype in ("endswith", "ends with"):
            conditions.append(col.ilike(f"%{val}"))
        elif ftype in ("notequal", "not equal"):
            conditions.append(col != val)
        else:
            conditions.append(col.ilike(f"%{val}%"))

    elif filter_type == "number" and filter_val is not None:
        try:
            num = float(filter_val)
        except (TypeError, ValueError):
            return conditions
        if ftype == "equals":
            conditions.append(col == num)
        elif ftype in ("notequal", "not equal"):
            conditions.append(col != num)
        elif ftype in ("lessthan", "less than"):
            conditions.append(col < num)
        elif ftype in ("lessthanorequal", "less than or equal"):
            conditions.append(col <= num)
        elif ftype in ("greaterthan", "greater than"):
            conditions.append(col > num)
        elif ftype in ("greaterthanorequal", "greater than or equal"):
            conditions.append(col >= num)
        elif ftype == "inrange" and filter_to is not None:
            try:
                num_to = float(filter_to)
                conditions.append(and_(col >= num, col <= num_to))
            except (TypeError, ValueError):
                conditions.append(col >= num)
        else:
            conditions.append(col == num)

    elif filter_type == "date" and filter_val:
        try:
            d = date.fromisoformat(str(filter_val)[:10])
            if ftype == "equals":
                conditions.append(col == d)
            elif ftype in ("lessthan", "less than"):
                conditions.append(col < d)
            elif ftype in ("greaterthan", "greater than"):
                conditions.append(col > d)
            else:
                conditions.append(col == d)
        except (TypeError, ValueError):
            pass

    return conditions


def _apply_filter_model(stmt, count_stmt, filter_model: dict, extra_columns: dict | None = None) -> tuple:
    """Apply AG Grid filter model to query. Returns (stmt, count_stmt) with filters applied."""
    all_conditions = []
    for col_id, fm in filter_model.items():
        if not fm or not isinstance(fm, dict):
            continue

        if col_id in PRICE_COLUMNS:
            col = getattr(Price, col_id, None)
        elif col_id in CALC_COLUMNS:
            col = getattr(CalculatedMetric, col_id, None)
        elif col_id in DIVIDEND_COLUMNS:
            col = (extra_columns or {}).get(col_id)
        elif col_id in FLOAT_COLUMNS:
            attr = "is_pro_rata" if col_id == "pro_rata" else col_id
            col = getattr(FloatingRateParam, attr, None)
        elif col_id in RATING_COLUMNS:
            col = getattr(CreditRating, col_id, None)
        elif col_id in ETF_HOLDING_COLUMNS:
            col = (extra_columns or {}).get(col_id)
        else:
            col = getattr(Security, col_id, None)

        conditions = _parse_single_filter(col, fm)
        all_conditions.extend(conditions)

    if all_conditions:
        combined = and_(*all_conditions)
        stmt = stmt.where(combined)
        count_stmt = count_stmt.where(combined)
    return stmt, count_stmt


class SecurityResponse(BaseModel):
    """Response schema for a single security (Step 10.2 + 10.3 + 11.5 columns)."""

    id: int
    symbol: str
    company_name: str
    common_stock_symbol: str | None = None
    cusip: str | None = None
    sedol: str | None = None
    figi: str | None = None
    par: float | None
    coupon: float | None
    annual_amount: float | None
    security_type: str | None
    rate_type: str | None = None
    exchange: str | None
    sector: str | None
    sic_classification: str | None = None  # Step 20.1: Classification
    gics_industry: str | None = None  # Step 20.1: Classification
    is_cumulative: bool
    is_suspended: bool = False
    frequency: int | None
    distribution_dates: str | None = None  # Step 19.5
    call_date: date | None = None
    maturity_date: date | None = None
    seniority: str | None = None
    is_tax_deductible: bool | None = None  # Step 20.2: Fundamentals
    ipo_date: date | None = None  # Step 20.2: Fundamentals (IPO)
    years_since_ipo: float | None = None  # Step 20.2: from calculated_metrics
    current_annual_amount: float | None = None  # Step 20.2: from calculated_metrics (floaters)
    fi_type: str | None = None  # Step 20.2: Fundamentals
    issue_size: int | None = None  # Step 20.2: Fundamentals (Issue)
    market_cap: float | None = None  # Step 20.2: Fundamentals
    last: float | None = None
    change_pct: float | None = None
    net_change: float | None = None
    price_stale: bool = False
    cy: float | None = None  # Step 11.5: Current Yield from calculated_metrics
    cy_fixed: float | None = None  # Step 11.6: CY Fixed variant
    cy_div: float | None = None   # Step 11.6: CY Div variant
    cy_float: float | None = None # Step 14.5: CY Float variant
    accumulated_dividend: float | None = None  # Step 12.7
    last_stripped: float | None = None  # Step 12.7
    par_stripped_pct: float | None = None  # Step 12.7
    cy_stripped: float | None = None  # Step 12.7
    dividends_until_call: float | None = None  # Step 13.10
    years_until_call: float | None = None  # Step 13.10
    ytc_simple: float | None = None  # Step 13.11
    ytc_xirr: float | None = None  # Step 13.11
    ytc30: float | None = None  # Step 13.11
    ytm_simple: float | None = None  # Step 13.11
    ytm_xirr: float | None = None  # Step 13.11
    dividends_until_maturity: float | None = None  # Step 13.10
    years_until_maturity: float | None = None  # Step 13.10
    yt30: float | None = None  # Step 15.7
    dividends_until_30: float | None = None  # Step 15.7
    ytw: float | None = None  # Step 15.7
    ex_dividend: date | None = None  # Step 19.4
    days_to_ex_dividend: int | None = None  # Step 19.4
    dividend: float | None = None  # Step 19.4

    # Step 20.3: Float columns (from floating_rate_params)
    benchmark_type: str | None = None
    benchmark_rate: float | None = None
    fixed_rate: float | None = None
    arrc_value: float | None = None
    min_rate: float | None = None
    max_rate: float | None = None
    pro_rata: bool | None = None

    # Step 20.4: Ratings (from credit_ratings)
    sp_rating: str | None = None
    sp_outlook: str | None = None
    sp_date: date | None = None
    moodys_rating: str | None = None
    moodys_outlook: str | None = None
    moodys_date: date | None = None
    fitch_rating: str | None = None
    fitch_outlook: str | None = None
    fitch_date: date | None = None

    # Step 20.5: Earnings (from securities table - parent company EPS)
    eps_report_date: date | None = None
    eps: float | None = None
    eps_estimated: float | None = None
    eps_surprise: float | None = None
    eps_fiscal_period: str | None = None
    next_report_date: date | None = None
    next_eps_estimated: float | None = None
    next_fiscal_period: str | None = None

    # Step 20.6: ETF Holdings (shares for each of 14 ETFs; latest snapshot per ETF)
    etf_pff: int | None = None
    etf_pgx: int | None = None
    etf_fpe: int | None = None
    etf_pgf: int | None = None
    etf_vrp: int | None = None
    etf_psk: int | None = None
    etf_pfxf: int | None = None
    etf_pffd: int | None = None
    etf_eprf: int | None = None
    etf_pffa: int | None = None
    etf_pffv: int | None = None
    etf_pffr: int | None = None
    etf_spff: int | None = None
    etf_pfld: int | None = None

    # Step 20.7: ETF % of Issue = (ETF shares / issue_size) × 100 (computed)
    etf_pff_pct: float | None = None
    etf_pgx_pct: float | None = None
    etf_fpe_pct: float | None = None
    etf_pgf_pct: float | None = None
    etf_vrp_pct: float | None = None
    etf_psk_pct: float | None = None
    etf_pfxf_pct: float | None = None
    etf_pffd_pct: float | None = None
    etf_eprf_pct: float | None = None
    etf_pffa_pct: float | None = None
    etf_pffv_pct: float | None = None
    etf_pffr_pct: float | None = None
    etf_spff_pct: float | None = None
    etf_pfld_pct: float | None = None

    # Step 20.8: ETF Market Value = ETF shares × Last Price (computed)
    etf_pff_mv: float | None = None
    etf_pgx_mv: float | None = None
    etf_fpe_mv: float | None = None
    etf_pgf_mv: float | None = None
    etf_vrp_mv: float | None = None
    etf_psk_mv: float | None = None
    etf_pfxf_mv: float | None = None
    etf_pffd_mv: float | None = None
    etf_eprf_mv: float | None = None
    etf_pffa_mv: float | None = None
    etf_pffv_mv: float | None = None
    etf_pffr_mv: float | None = None
    etf_spff_mv: float | None = None
    etf_pfld_mv: float | None = None

    # Step 20.9: ETF 10-Day Delta (change in shares vs 10 trading days ago; from etf_holdings)
    etf_pff_delta: float | None = None
    etf_pgx_delta: float | None = None
    etf_fpe_delta: float | None = None
    etf_pgf_delta: float | None = None
    etf_vrp_delta: float | None = None
    etf_psk_delta: float | None = None
    etf_pfxf_delta: float | None = None
    etf_pffd_delta: float | None = None
    etf_eprf_delta: float | None = None
    etf_pffa_delta: float | None = None
    etf_pffv_delta: float | None = None
    etf_pffr_delta: float | None = None
    etf_spff_delta: float | None = None
    etf_pfld_delta: float | None = None

    # Step 20.10: ETF % Volume (from calculated_metrics; sum(|delta|) / daily volume × 100)
    etf_volume_pct: float | None = None

    model_config = {"from_attributes": True}


class PaginatedSecuritiesResponse(BaseModel):
    """Paginated response for GET /api/securities (Step 9.9)."""

    total: int
    page: int
    limit: int
    pages: int
    data: list[SecurityResponse]


class SecuritySummary(BaseModel):
    symbol: str
    company_name: str
    sector: str | None = None
    result_type: str = "preferred"  # "preferred" | "common"
    fi_type: str | None = None  # "PFD" | "ETD" | "CONV" | None (for common stocks)
    rate_type: str | None = None  # "Fixed" | "Float" | "Fixed-to-Float" | None
    cy: float | None = None  # Current yield from calculated_metrics
    is_suspended: bool = False  # Dividend suspended flag


@router.get("/securities", response_model=PaginatedSecuritiesResponse)
async def get_securities(
    response: Response,
    db: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    limit: int = Query(50, ge=1, le=200, description="Rows per page"),
    sort: str = Query("symbol", description="Column to sort by"),
    order: str = Query("asc", description="asc or desc"),
    search: str | None = Query(None, description="Filter by symbol or company name"),
    common_stock: str | None = Query(None, description="Filter by parent common stock symbol"),
    sector: str | None = Query(None, description="Filter by sector"),
    gics_industry: str | None = Query(None, description="Filter by GICS industry"),
    security_type: str | None = Query(None, description="Filter by security type"),
    fi_type: str | None = Query(None, description="Filter by FI type"),
    rate_type: str | None = Query(None, description="Filter by rate type"),
    seniority: str | None = Query(None, description="Filter by seniority"),
    exchange: str | None = Query(None, description="Filter by exchange"),
    sp_rating_bucket: str | None = Query(None, description="Filter by derived S&P rating bucket"),
    benchmark_type: str | None = Query(None, description="Filter by benchmark type"),
    filter_model_json: str | None = Query(
        None, alias="filter", description="AG Grid filter model JSON"
    ),
    current_user=Depends(get_optional_current_user),
) -> PaginatedSecuritiesResponse:
    """
    Return paginated securities from the database.

    Step 9.9: Pagination to avoid sending all ~700 rows at once.
    Step 10.2: Join prices for Last, Change% columns.
    Step 10.7: Server-side filtering via filter param.
    """
    is_pro = bool(
        current_user is not None
        and hasattr(current_user, "effective_tier")
        and current_user.effective_tier == "pro"
    )
    if not is_pro:
        limit = min(limit, 50)
        response.headers["X-Tier-Limited"] = "true"
    parsed_filter_model: dict | None = None
    if filter_model_json and filter_model_json.strip():
        try:
            candidate_filter_model = json.loads(filter_model_json)
            if isinstance(candidate_filter_model, dict) and candidate_filter_model:
                parsed_filter_model = candidate_filter_model
        except json.JSONDecodeError:
            parsed_filter_model = None

    cache_key = securities_list_cache_key(
        _normalize_securities_query_params(
            page=page,
            limit=limit,
            sort=sort,
            order=order,
            search=search,
            common_stock=common_stock,
            sector=sector,
            gics_industry=gics_industry,
            security_type=security_type,
            fi_type=fi_type,
            rate_type=rate_type,
            seniority=seniority,
            exchange=exchange,
            sp_rating_bucket=sp_rating_bucket,
            benchmark_type=benchmark_type,
            filter_model=parsed_filter_model,
        )
    )
    cache = get_api_cache()
    cached_payload = cache.get_json(cache_key)
    if isinstance(cached_payload, dict):
        _set_cache_headers(response, "HIT")
        return PaginatedSecuritiesResponse.model_validate(cached_payload)

    _set_cache_headers(response, "MISS")

    # Build base query with left join Price and CalculatedMetric (Step 11.5)
    today = date.today()
    ranked_next_dividend = (
        select(
            Dividend.security_id.label("security_id"),
            Dividend.ex_date.label("ex_date"),
            Dividend.amount.label("amount"),
            func.row_number()
            .over(partition_by=Dividend.security_id, order_by=Dividend.ex_date.asc())
            .label("rn"),
        )
        .where(Dividend.ex_date >= today)
        .subquery("ranked_next_dividend")
    )
    next_dividend = (
        select(
            ranked_next_dividend.c.security_id,
            ranked_next_dividend.c.ex_date,
            ranked_next_dividend.c.amount,
        )
        .where(ranked_next_dividend.c.rn == 1)
        .subquery("next_dividend")
    )

    # Step 20.6: Latest ETF holdings per security (one row per security, 14 share columns)
    _latest_etf_dates = (
        select(
            EtfHolding.etf_symbol,
            func.max(EtfHolding.snapshot_date).label("md"),
        )
        .group_by(EtfHolding.etf_symbol)
        .subquery("latest_etf_dates")
    )
    _latest_etf_holdings = (
        select(
            EtfHolding.security_id,
            EtfHolding.etf_symbol,
            EtfHolding.shares,
            EtfHolding.delta_10d,
        )
        .select_from(EtfHolding)
        .join(
            _latest_etf_dates,
            and_(
                EtfHolding.etf_symbol == _latest_etf_dates.c.etf_symbol,
                EtfHolding.snapshot_date == _latest_etf_dates.c.md,
            ),
        )
        .subquery("latest_etf_holdings")
    )
    _etf_pivot_cols = [
        func.max(
            case(
                (_latest_etf_holdings.c.etf_symbol == etf, _latest_etf_holdings.c.shares),
                else_=None,
            )
        ).label(f"etf_{etf.lower()}")
        for etf in ETF_SYMBOLS
    ]
    _etf_delta_pivot_cols = [
        func.max(
            case(
                (_latest_etf_holdings.c.etf_symbol == etf, _latest_etf_holdings.c.delta_10d),
                else_=None,
            )
        ).label(f"etf_{etf.lower()}_delta")
        for etf in ETF_SYMBOLS
    ]
    etf_shares_subq = (
        select(_latest_etf_holdings.c.security_id, *_etf_pivot_cols, *_etf_delta_pivot_cols)
        .group_by(_latest_etf_holdings.c.security_id)
        .subquery("etf_shares")
    )

    _etf_extra_columns = {f"etf_{etf.lower()}": getattr(etf_shares_subq.c, f"etf_{etf.lower()}") for etf in ETF_SYMBOLS}

    stmt = (
        select(
            Security,
            Price,
            CalculatedMetric,
            next_dividend.c.ex_date.label("ex_dividend"),
            next_dividend.c.amount.label("dividend"),
            FloatingRateParam,
            CreditRating,
            *[getattr(etf_shares_subq.c, f"etf_{etf.lower()}") for etf in ETF_SYMBOLS],
            *[getattr(etf_shares_subq.c, f"etf_{etf.lower()}_delta") for etf in ETF_SYMBOLS],
        )
        .outerjoin(Price, Security.id == Price.security_id)
        .outerjoin(CalculatedMetric, Security.id == CalculatedMetric.security_id)
        .outerjoin(next_dividend, Security.id == next_dividend.c.security_id)
        .outerjoin(FloatingRateParam, Security.id == FloatingRateParam.security_id)
        .outerjoin(CreditRating, Security.id == CreditRating.security_id)
        .outerjoin(etf_shares_subq, Security.id == etf_shares_subq.c.security_id)
    )
    count_stmt = (
        select(func.count())
        .select_from(Security)
        .outerjoin(Price, Security.id == Price.security_id)
        .outerjoin(CalculatedMetric, Security.id == CalculatedMetric.security_id)
        .outerjoin(next_dividend, Security.id == next_dividend.c.security_id)
        .outerjoin(FloatingRateParam, Security.id == FloatingRateParam.security_id)
        .outerjoin(CreditRating, Security.id == CreditRating.security_id)
        .outerjoin(etf_shares_subq, Security.id == etf_shares_subq.c.security_id)
    )

    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Security.symbol.ilike(q),
                Security.company_name.ilike(q),
            )
        )
        count_stmt = count_stmt.where(
            or_(
                Security.symbol.ilike(q),
                Security.company_name.ilike(q),
            )
        )

    if common_stock and common_stock.strip():
        cs = common_stock.strip().upper()
        stmt = stmt.where(Security.common_stock_symbol == cs)
        count_stmt = count_stmt.where(Security.common_stock_symbol == cs)

    stmt, count_stmt = _apply_group_dimension_filters(
        stmt,
        count_stmt,
        {
            "sector": sector,
            "gics_industry": gics_industry,
            "security_type": security_type,
            "fi_type": fi_type,
            "rate_type": rate_type,
            "seniority": seniority,
            "exchange": exchange,
            "sp_rating_bucket": sp_rating_bucket,
            "benchmark_type": benchmark_type,
        },
    )

    # Apply AG Grid filter model (Step 10.7)
    _extra_filter_cols = {
        "ex_dividend": next_dividend.c.ex_date,
        "days_to_ex_dividend": next_dividend.c.ex_date,
        "dividend": next_dividend.c.amount,
        **_etf_extra_columns,
    }
    if parsed_filter_model:
        stmt, count_stmt = _apply_filter_model(
            stmt,
            count_stmt,
            parsed_filter_model,
            extra_columns=_extra_filter_cols,
        )

    # Get total count
    total_result = await db.execute(count_stmt)
    total = total_result.scalar() or 0

    # Latest successful price update timestamp across all rows.
    latest_price_result = await db.execute(select(func.max(Price.fetched_at)))
    latest_price_fetched_at = latest_price_result.scalar_one_or_none()

    # Sort - validate column exists on Security, Price, or CalculatedMetric
    if sort in ("last", "change_pct"):
        sort_col = getattr(Price, sort, None)
        if sort_col is not None:
            stmt = stmt.order_by(
                sort_col.desc().nullslast() if order == "desc" else sort_col.asc().nullslast()
            )
        else:
            stmt = stmt.order_by(Security.symbol.asc())
    elif sort in CALC_COLUMNS:
        sort_col = getattr(CalculatedMetric, sort, None)
        if sort_col is not None:
            stmt = stmt.order_by(
                sort_col.desc().nullslast() if order == "desc" else sort_col.asc().nullslast()
            )
        else:
            stmt = stmt.order_by(Security.symbol.asc())
    elif sort in DIVIDEND_COLUMNS:
        if sort == "dividend":
            sort_col = next_dividend.c.amount
        else:
            # days_to_ex_dividend follows ex_dividend ordering for a fixed current date.
            sort_col = next_dividend.c.ex_date
        stmt = stmt.order_by(sort_col.desc().nullslast() if order == "desc" else sort_col.asc().nullslast())
    elif sort in FLOAT_COLUMNS:
        sort_attr = "is_pro_rata" if sort == "pro_rata" else sort
        sort_col = getattr(FloatingRateParam, sort_attr, None)
        if sort_col is not None:
            stmt = stmt.order_by(
                sort_col.desc().nullslast() if order == "desc" else sort_col.asc().nullslast()
            )
        else:
            stmt = stmt.order_by(Security.symbol.asc())
    elif sort in RATING_COLUMNS:
        sort_col = getattr(CreditRating, sort, None)
        if sort_col is not None:
            stmt = stmt.order_by(
                sort_col.desc().nullslast() if order == "desc" else sort_col.asc().nullslast()
            )
        else:
            stmt = stmt.order_by(Security.symbol.asc())
    elif sort in ETF_HOLDING_COLUMNS:
        sort_col = _etf_extra_columns.get(sort)
        if sort_col is not None:
            stmt = stmt.order_by(
                sort_col.desc().nullslast() if order == "desc" else sort_col.asc().nullslast()
            )
        else:
            stmt = stmt.order_by(Security.symbol.asc())
    else:
        sort_col = getattr(Security, sort, None)
        if sort_col is None:
            sort_col = Security.symbol
        stmt = stmt.order_by(sort_col.desc() if order == "desc" else sort_col.asc())

    # Paginate
    offset = (page - 1) * limit
    stmt = stmt.offset(offset).limit(limit)
    result = await db.execute(stmt)
    rows = result.all()

    # Build response with price, calculated, and float data
    # Convert Decimal to float for JSON serialization (SQLAlchemy Numeric returns Decimal)
    def _to_float(v):
        return float(v) if v is not None else None

    # Live benchmark rates for float columns (override stale frp.benchmark_rate)
    live_benchmarks = await _fetch_latest_benchmark_rates(db)

    data = []
    for row in rows:
        # 7 base + 14 etf shares + 14 etf deltas = 35
        sec, price, calc, ex_dividend, dividend_amount, frp, cr, *etf_values = row
        etf_shares_list = etf_values[:14]
        etf_delta_list = etf_values[14:28] if len(etf_values) >= 28 else []
        d = SecurityResponse.model_validate(sec)
        d.last = _to_float(price.last) if price else None
        d.change_pct = _to_float(price.change_pct) if price else None
        d.net_change = _to_float(price.net_change) if price else None
        d.price_stale = bool(
            price is None
            or latest_price_fetched_at is None
            or price.fetched_at is None
            or price.fetched_at < latest_price_fetched_at
        )
        d.cy = _to_float(calc.cy) if calc else None
        d.cy_fixed = _to_float(calc.cy_fixed) if calc else None
        d.cy_div = _to_float(calc.cy_div) if calc else None
        d.cy_float = _to_float(calc.cy_float) if calc else None
        d.accumulated_dividend = _to_float(calc.accumulated_dividend) if calc else None
        d.last_stripped = _to_float(calc.last_stripped) if calc else None
        d.par_stripped_pct = _to_float(calc.par_stripped_pct) if calc else None
        d.cy_stripped = _to_float(calc.cy_stripped) if calc else None
        d.dividends_until_call = _to_float(calc.dividends_until_call) if calc else None
        d.years_until_call = _to_float(calc.years_until_call) if calc else None
        d.ytc_simple = _to_float(calc.ytc_simple) if calc else None
        d.ytc_xirr = _to_float(calc.ytc_xirr) if calc else None
        d.ytc30 = _to_float(calc.ytc30) if calc else None
        d.ytm_simple = _to_float(calc.ytm_simple) if calc else None
        d.ytm_xirr = _to_float(calc.ytm_xirr) if calc else None
        d.dividends_until_maturity = _to_float(calc.dividends_until_maturity) if calc else None
        d.years_until_maturity = _to_float(calc.years_until_maturity) if calc else None
        d.yt30 = _to_float(calc.yt30) if calc else None
        d.dividends_until_30 = _to_float(calc.dividends_until_30) if calc else None
        d.ytw = _to_float(calc.ytw) if calc else None
        calc_etf_volume_pct = _to_float(calc.etf_volume_pct) if calc else None
        d.current_annual_amount = _to_float(calc.current_annual_amount) if calc else None
        d.years_since_ipo = _to_float(calc.years_since_ipo) if calc else None
        d.ex_dividend = ex_dividend
        d.days_to_ex_dividend = (ex_dividend - today).days if ex_dividend is not None else None
        d.dividend = _to_float(dividend_amount)
        # Step 20.3: Float columns from floating_rate_params
        if frp:
            d.benchmark_type = frp.benchmark_type
            # Use live benchmark rate from benchmark_rates table; fall back to stale cached value
            live_rate = live_benchmarks.get(frp.benchmark_type) if frp.benchmark_type else None
            d.benchmark_rate = live_rate if live_rate is not None else _to_float(frp.benchmark_rate)
            d.fixed_rate = _to_float(frp.fixed_rate)
            d.arrc_value = _to_float(frp.arrc_value)
            d.min_rate = _to_float(frp.min_rate)
            d.max_rate = _to_float(frp.max_rate)
            d.pro_rata = frp.is_pro_rata
        # Step 20.4: Ratings from credit_ratings
        if cr:
            d.sp_rating = cr.sp_rating
            d.sp_outlook = cr.sp_outlook
            d.sp_date = cr.sp_date
            d.moodys_rating = cr.moodys_rating
            d.moodys_outlook = cr.moodys_outlook
            d.moodys_date = cr.moodys_date
            d.fitch_rating = cr.fitch_rating
            d.fitch_outlook = cr.fitch_outlook
            d.fitch_date = cr.fitch_date
        # Step 20.6: ETF Holdings (shares for 14 ETFs)
        for i, etf in enumerate(ETF_SYMBOLS):
            val = etf_shares_list[i] if i < len(etf_shares_list) else None
            setattr(d, f"etf_{etf.lower()}", int(val) if val is not None else None)
        # Step 20.9: ETF 10-Day Delta (change in shares vs 10 trading days ago)
        for i, etf in enumerate(ETF_SYMBOLS):
            val = etf_delta_list[i] if i < len(etf_delta_list) else None
            setattr(d, f"etf_{etf.lower()}_delta", _to_float(val) if val is not None else None)
        # Step 21.8: ETF % Volume derived from current ETF delta snapshot and daily volume.
        derived_etf_volume_pct = _compute_etf_volume_pct(etf_delta_list, price.volume if price else None)
        d.etf_volume_pct = derived_etf_volume_pct if derived_etf_volume_pct is not None else calc_etf_volume_pct
        # Step 20.7: ETF % of Issue = (shares / issue_size) × 100
        issue_size_val = d.issue_size
        if issue_size_val and int(issue_size_val) > 0:
            for etf in ETF_SYMBOLS:
                shares_val = getattr(d, f"etf_{etf.lower()}")
                if shares_val is not None:
                    pct = float(shares_val) / float(issue_size_val) * 100.0
                    setattr(d, f"etf_{etf.lower()}_pct", round(pct, 4))
        # Step 20.8: ETF Market Value = shares × Last Price
        last_val = d.last
        if last_val is not None:
            for etf in ETF_SYMBOLS:
                shares_val = getattr(d, f"etf_{etf.lower()}")
                if shares_val is not None:
                    mv = float(shares_val) * float(last_val)
                    setattr(d, f"etf_{etf.lower()}_mv", round(mv, 2))
        data.append(d)

    pages = (total + limit - 1) // limit if total > 0 else 1

    payload = PaginatedSecuritiesResponse(
        total=total,
        page=page,
        limit=limit,
        pages=pages,
        data=data,
    )
    cache.set_json(
        cache_key,
        payload.model_dump(mode="json"),
        SECURITIES_CACHE_TTL_SECONDS,
    )
    return payload


# ---------------------------------------------------------------------------
# Step 28.7 / Step 32.3: GET /api/securities/search — symbol autocomplete
# ---------------------------------------------------------------------------


@router.get("/securities/search", response_model=list[SecuritySummary])
async def search_securities(
    q: str = Query(..., min_length=2, description="Search by symbol or company name"),
    limit: int = Query(10, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
) -> list[SecuritySummary]:
    from routers.dashboard import _clean_company_name

    query = q.strip()
    if len(query) < 2:
        return []

    symbol_prefix = f"{query.upper()}%"
    company_contains = f"%{query}%"

    # --- Preferred stocks / baby bonds (with fi_type, rate_type, cy) ---
    rank_preferred = case((func.upper(Security.symbol).like(symbol_prefix), 0), else_=1)
    preferred_stmt = (
        select(
            Security.symbol,
            Security.company_name,
            Security.sector,
            Security.fi_type,
            Security.rate_type,
            Security.is_suspended,
            CalculatedMetric.cy,
            rank_preferred.label("rank"),
        )
        .outerjoin(CalculatedMetric, CalculatedMetric.security_id == Security.id)
        .where(
            or_(
                func.upper(Security.symbol).like(symbol_prefix),
                Security.company_name.ilike(company_contains),
            )
        )
        .limit(limit)
    )

    # --- Common stocks: fetch all matching (common_stock_symbol, company_name, sector) rows ---
    # We'll deduplicate in Python and clean the names there.
    common_stmt = (
        select(
            Security.common_stock_symbol,
            Security.company_name,
            Security.sector,
        )
        .where(
            Security.common_stock_symbol.isnot(None),
            or_(
                func.upper(Security.common_stock_symbol).like(symbol_prefix),
                Security.company_name.ilike(company_contains),
            ),
        )
    )

    preferred_result = await db.execute(preferred_stmt)
    common_result = await db.execute(common_stmt)

    preferred_rows = preferred_result.all()

    # Deduplicate common stocks: one entry per common_stock_symbol, shortest cleaned name wins
    common_map: dict[str, tuple[str, str | None]] = {}  # symbol -> (clean_name, sector)
    for row in common_result.all():
        sym = row.common_stock_symbol
        cleaned = _clean_company_name(row.company_name) or row.company_name
        if sym not in common_map or len(cleaned) < len(common_map[sym][0]):
            common_map[sym] = (cleaned, row.sector)

    # Sort commons: symbol-prefix matches first, then alphabetically
    def _common_rank(sym: str) -> tuple[int, str]:
        return (0 if sym.upper().startswith(query.upper()) else 1, sym)

    sorted_commons = sorted(common_map.items(), key=lambda kv: _common_rank(kv[0]))

    results: list[SecuritySummary] = []

    # Interleave preferred (ranked) first, then fill remaining slots with commons
    for row in preferred_rows:
        results.append(
            SecuritySummary(
                symbol=row.symbol,
                company_name=row.company_name,
                sector=row.sector,
                fi_type=row.fi_type,
                rate_type=row.rate_type,
                cy=float(row.cy) if row.cy is not None else None,
                is_suspended=bool(row.is_suspended),
                result_type="preferred",
            )
        )

    for sym, (name, sector) in sorted_commons:
        results.append(
            SecuritySummary(
                symbol=sym,
                company_name=name,
                sector=sector,
                fi_type=None,
                result_type="common",
            )
        )

    # Sort combined: symbol-prefix matches first, preferred before common on equal rank
    def _result_rank(r: SecuritySummary) -> tuple[int, int, str]:
        symbol_match = 0 if r.symbol.upper().startswith(query.upper()) else 1
        type_order = 0 if r.result_type == "preferred" else 1
        return (symbol_match, type_order, r.symbol)

    results.sort(key=_result_rank)
    return results[:limit]


# ---------------------------------------------------------------------------
# Step 29.1: GET /api/securities/{symbol} — single security detail endpoint
# ---------------------------------------------------------------------------

@router.get("/securities/{symbol}", response_model=SecurityResponse)
async def get_security(
    symbol: str,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> SecurityResponse:
    """
    Return full detail for a single security by symbol.
    Used by the Security Detail page (/security/{symbol}).
    """
    sym = symbol.strip().upper()
    cache = get_api_cache()
    cache_key = security_detail_cache_key(sym)
    cached_payload = cache.get_json(cache_key)
    if isinstance(cached_payload, dict):
        _set_cache_headers(response, "HIT")
        return SecurityResponse.model_validate(cached_payload)

    _set_cache_headers(response, "MISS")
    today = date.today()

    # --- subqueries reused from the list endpoint ---
    ranked_next_dividend = (
        select(
            Dividend.security_id.label("security_id"),
            Dividend.ex_date.label("ex_date"),
            Dividend.amount.label("amount"),
            func.row_number()
            .over(partition_by=Dividend.security_id, order_by=Dividend.ex_date.asc())
            .label("rn"),
        )
        .where(Dividend.ex_date >= today)
        .subquery("ranked_next_dividend")
    )
    next_dividend = (
        select(
            ranked_next_dividend.c.security_id,
            ranked_next_dividend.c.ex_date,
            ranked_next_dividend.c.amount,
        )
        .where(ranked_next_dividend.c.rn == 1)
        .subquery("next_dividend")
    )

    _latest_etf_dates = (
        select(
            EtfHolding.etf_symbol,
            func.max(EtfHolding.snapshot_date).label("md"),
        )
        .group_by(EtfHolding.etf_symbol)
        .subquery("latest_etf_dates")
    )
    _latest_etf_holdings = (
        select(
            EtfHolding.security_id,
            EtfHolding.etf_symbol,
            EtfHolding.shares,
            EtfHolding.delta_10d,
        )
        .select_from(EtfHolding)
        .join(
            _latest_etf_dates,
            and_(
                EtfHolding.etf_symbol == _latest_etf_dates.c.etf_symbol,
                EtfHolding.snapshot_date == _latest_etf_dates.c.md,
            ),
        )
        .subquery("latest_etf_holdings")
    )
    _etf_pivot_cols = [
        func.max(
            case(
                (_latest_etf_holdings.c.etf_symbol == etf, _latest_etf_holdings.c.shares),
                else_=None,
            )
        ).label(f"etf_{etf.lower()}")
        for etf in ETF_SYMBOLS
    ]
    _etf_delta_pivot_cols = [
        func.max(
            case(
                (_latest_etf_holdings.c.etf_symbol == etf, _latest_etf_holdings.c.delta_10d),
                else_=None,
            )
        ).label(f"etf_{etf.lower()}_delta")
        for etf in ETF_SYMBOLS
    ]
    etf_shares_subq = (
        select(_latest_etf_holdings.c.security_id, *_etf_pivot_cols, *_etf_delta_pivot_cols)
        .group_by(_latest_etf_holdings.c.security_id)
        .subquery("etf_shares")
    )

    stmt = (
        select(
            Security,
            Price,
            CalculatedMetric,
            next_dividend.c.ex_date,
            next_dividend.c.amount,
            FloatingRateParam,
            CreditRating,
            *[getattr(etf_shares_subq.c, f"etf_{etf.lower()}") for etf in ETF_SYMBOLS],
            *[getattr(etf_shares_subq.c, f"etf_{etf.lower()}_delta") for etf in ETF_SYMBOLS],
        )
        .select_from(Security)
        .outerjoin(Price, Price.security_id == Security.id)
        .outerjoin(CalculatedMetric, CalculatedMetric.security_id == Security.id)
        .outerjoin(next_dividend, next_dividend.c.security_id == Security.id)
        .outerjoin(FloatingRateParam, FloatingRateParam.security_id == Security.id)
        .outerjoin(CreditRating, CreditRating.security_id == Security.id)
        .outerjoin(etf_shares_subq, etf_shares_subq.c.security_id == Security.id)
        .where(func.lower(Security.symbol) == sym.lower())
    )

    result = await db.execute(stmt)
    row = result.first()

    if row is None:
        raise HTTPException(status_code=404, detail=f"Security '{sym}' not found")

    sec, price, calc, ex_dividend, dividend_amount, frp, cr, *etf_values = row
    etf_shares_list = etf_values[:14]
    etf_delta_list = etf_values[14:28] if len(etf_values) >= 28 else []

    def _to_float(v):
        return float(v) if v is not None else None

    d = SecurityResponse.model_validate(sec)
    d.last = _to_float(price.last) if price else None
    d.change_pct = _to_float(price.change_pct) if price else None
    d.net_change = _to_float(price.net_change) if price else None
    d.price_stale = bool(price is None)
    d.cy = _to_float(calc.cy) if calc else None
    d.cy_fixed = _to_float(calc.cy_fixed) if calc else None
    d.cy_div = _to_float(calc.cy_div) if calc else None
    d.cy_float = _to_float(calc.cy_float) if calc else None
    d.accumulated_dividend = _to_float(calc.accumulated_dividend) if calc else None
    d.last_stripped = _to_float(calc.last_stripped) if calc else None
    d.par_stripped_pct = _to_float(calc.par_stripped_pct) if calc else None
    d.cy_stripped = _to_float(calc.cy_stripped) if calc else None
    d.dividends_until_call = _to_float(calc.dividends_until_call) if calc else None
    d.years_until_call = _to_float(calc.years_until_call) if calc else None
    d.ytc_simple = _to_float(calc.ytc_simple) if calc else None
    d.ytc_xirr = _to_float(calc.ytc_xirr) if calc else None
    d.ytc30 = _to_float(calc.ytc30) if calc else None
    d.ytm_simple = _to_float(calc.ytm_simple) if calc else None
    d.ytm_xirr = _to_float(calc.ytm_xirr) if calc else None
    d.dividends_until_maturity = _to_float(calc.dividends_until_maturity) if calc else None
    d.years_until_maturity = _to_float(calc.years_until_maturity) if calc else None
    d.yt30 = _to_float(calc.yt30) if calc else None
    d.dividends_until_30 = _to_float(calc.dividends_until_30) if calc else None
    d.ytw = _to_float(calc.ytw) if calc else None
    d.current_annual_amount = _to_float(calc.current_annual_amount) if calc else None
    d.years_since_ipo = _to_float(calc.years_since_ipo) if calc else None
    d.ex_dividend = ex_dividend
    d.days_to_ex_dividend = (ex_dividend - today).days if ex_dividend is not None else None
    d.dividend = _to_float(dividend_amount)
    if frp:
        d.benchmark_type = frp.benchmark_type
        # Use live benchmark rate from benchmark_rates; fall back to stale cached value
        _live_benchmarks = await _fetch_latest_benchmark_rates(db)
        _live_rate = _live_benchmarks.get(frp.benchmark_type) if frp.benchmark_type else None
        d.benchmark_rate = _live_rate if _live_rate is not None else _to_float(frp.benchmark_rate)
        d.fixed_rate = _to_float(frp.fixed_rate)
        d.arrc_value = _to_float(frp.arrc_value)
        d.min_rate = _to_float(frp.min_rate)
        d.max_rate = _to_float(frp.max_rate)
        d.pro_rata = frp.is_pro_rata
    if cr:
        d.sp_rating = cr.sp_rating
        d.sp_outlook = cr.sp_outlook
        d.sp_date = cr.sp_date
        d.moodys_rating = cr.moodys_rating
        d.moodys_outlook = cr.moodys_outlook
        d.moodys_date = cr.moodys_date
        d.fitch_rating = cr.fitch_rating
        d.fitch_outlook = cr.fitch_outlook
        d.fitch_date = cr.fitch_date
    for i, etf in enumerate(ETF_SYMBOLS):
        val = etf_shares_list[i] if i < len(etf_shares_list) else None
        setattr(d, f"etf_{etf.lower()}", int(val) if val is not None else None)
    for i, etf in enumerate(ETF_SYMBOLS):
        val = etf_delta_list[i] if i < len(etf_delta_list) else None
        setattr(d, f"etf_{etf.lower()}_delta", _to_float(val) if val is not None else None)
    issue_size_val = d.issue_size
    if issue_size_val and int(issue_size_val) > 0:
        for etf in ETF_SYMBOLS:
            shares_val = getattr(d, f"etf_{etf.lower()}")
            if shares_val is not None:
                setattr(d, f"etf_{etf.lower()}_pct", round(float(shares_val) / float(issue_size_val) * 100.0, 4))
    last_val = d.last
    if last_val is not None:
        for etf in ETF_SYMBOLS:
            shares_val = getattr(d, f"etf_{etf.lower()}")
            if shares_val is not None:
                mv = float(shares_val) * float(last_val)
                setattr(d, f"etf_{etf.lower()}_mv", round(mv, 2))

    cache.set_json(
        cache_key,
        d.model_dump(mode="json"),
        SECURITIES_CACHE_TTL_SECONDS,
    )
    return d


# ---------------------------------------------------------------------------
# Step 29.2: GET /api/securities/{symbol}/chart — price chart OHLC data
# ---------------------------------------------------------------------------

# Range → days of history to fetch
_RANGE_DAYS: dict[str, int] = {
    "1D": 2,        # 2 days so we always have yesterday + today
    "1W": 10,
    "1M": 35,
    "3M": 100,
    "6M": 195,
    "1Y": 380,
    "5Y": 1830,
    "All": 7300,    # ~20 years
}


class OHLCBar(BaseModel):
    date: str
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    volume: int | None = None


class ChartResponse(BaseModel):
    symbol: str
    range: str
    candles: list[OHLCBar]
    source: str  # "fmp", "yahoo", or "db"


@router.get("/securities/{symbol}/chart", response_model=ChartResponse)
async def get_security_chart(
    symbol: str,
    range: str = Query("1Y", description="Time range: 1D, 1W, 1M, 3M, 6M, 1Y, 5Y, All"),
    db: AsyncSession = Depends(get_db),
) -> ChartResponse:
    """
    Return OHLC candlestick data for the security detail price chart.
    Tries FMP API first; then Yahoo; then falls back to the price_history DB table.
    """
    sym = symbol.strip().upper()
    # Preserve original casing for FMP API — _primary_fmp_symbol needs the lowercase 'p'
    # in preferred tickers (e.g. "CHMIpA") to produce the correct "CHMI-PA" FMP format.
    sym_original_case = symbol.strip()
    days = _RANGE_DAYS.get(range, 380)
    today = date.today()
    from_date = (today - timedelta(days=days)).isoformat()
    to_date = today.isoformat()

    fmp = _get_fmp()
    candles: list[OHLCBar] = []
    source = "fmp"

    if fmp is not None:
        try:
            bars = fmp.fetch_historical_prices(sym_original_case, from_date, to_date)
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
        except FMPServiceError as exc:
            logger.warning("FMP error fetching chart for %s: %s", sym, exc)

    # Yahoo Finance fallback
    if not candles:
        source = "yahoo"
        try:
            yahoo_svc = YahooFinanceService()
            bars = await asyncio.to_thread(
                yahoo_svc.fetch_historical_prices,
                sym_original_case,
                from_date,
                to_date,
            )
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
        except Exception as exc:
            logger.warning("Yahoo error fetching chart for %s: %s", sym, exc)

    # Fallback to price_history table
    if not candles:
        source = "db"
        sec_result = await db.execute(
            select(Security.id).where(func.lower(Security.symbol) == sym.lower())
        )
        sec_row = sec_result.first()
        if sec_row:
            ph_result = await db.execute(
                select(PriceHistory)
                .where(
                    PriceHistory.security_id == sec_row[0],
                    PriceHistory.price_date >= today - timedelta(days=days),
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

    return ChartResponse(symbol=sym, range=range, candles=candles, source=source)


# ---------------------------------------------------------------------------
# GET /api/securities/{symbol}/ex-dividend-dates — ex-dates for price chart markers
# ---------------------------------------------------------------------------


class ExDivDateItem(BaseModel):
    date: str  # YYYY-MM-DD
    amount: float | None = None
    is_suspended: bool = False


class ExDivDatesResponse(BaseModel):
    symbol: str
    dates: list[ExDivDateItem]


@router.get("/securities/{symbol}/ex-dividend-dates", response_model=ExDivDatesResponse)
async def get_ex_dividend_dates_for_chart(
    symbol: str,
    from_date: date | None = Query(
        None,
        description="ISO date lower bound (inclusive, YYYY-MM-DD). Defaults to ~20 years ago.",
    ),
    to_date: date | None = Query(
        None,
        description="ISO date upper bound (inclusive). Defaults to today + 365 days.",
    ),
    db: AsyncSession = Depends(get_db),
) -> ExDivDatesResponse:
    """
    Ex-dividend dates from the `dividends` table for chart markers (past and declared future).
    Unknown symbols (e.g. common stocks not in DB) return an empty `dates` list.
    """
    sym = symbol.strip().upper()
    today = date.today()
    fd = from_date if from_date is not None else (today - timedelta(days=7300))
    td = to_date if to_date is not None else (today + timedelta(days=365))
    if fd > td:
        return ExDivDatesResponse(symbol=sym, dates=[])

    sec_result = await db.execute(
        select(Security.id).where(func.lower(Security.symbol) == sym.lower())
    )
    sec_row = sec_result.first()
    if sec_row is None:
        return ExDivDatesResponse(symbol=sym, dates=[])

    result = await db.execute(
        select(Dividend)
        .where(
            Dividend.security_id == sec_row[0],
            Dividend.ex_date >= fd,
            Dividend.ex_date <= td,
        )
        .order_by(Dividend.ex_date.asc())
        .limit(200)
    )
    rows = result.scalars().all()
    dates = [
        ExDivDateItem(
            date=r.ex_date.isoformat(),
            amount=float(r.amount) if r.amount is not None else None,
            is_suspended=bool(r.is_suspended),
        )
        for r in rows
    ]
    return ExDivDatesResponse(symbol=sym, dates=dates)


# ---------------------------------------------------------------------------
# Step 29.4: GET /api/dividends/{symbol} — dividend history for detail page
# ---------------------------------------------------------------------------

class DividendEvent(BaseModel):
    ex_date: date
    declared_date: date | None = None
    payment_date: date | None = None
    amount: float | None = None
    is_suspended: bool = False


class DividendHistoryResponse(BaseModel):
    symbol: str
    events: list[DividendEvent]


@router.get("/dividends/{symbol}", response_model=DividendHistoryResponse)
async def get_dividend_history(
    symbol: str,
    limit: int = Query(12, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> DividendHistoryResponse:
    """
    Return up to `limit` most recent dividend events for a security.
    Used by the Security Detail page Dividend section (Step 29.4).
    """
    sym = symbol.strip().upper()
    sec_result = await db.execute(
        select(Security.id).where(func.lower(Security.symbol) == sym.lower())
    )
    sec_row = sec_result.first()
    if sec_row is None:
        raise HTTPException(status_code=404, detail=f"Security '{symbol}' not found")

    result = await db.execute(
        select(Dividend)
        .where(Dividend.security_id == sec_row[0])
        .order_by(Dividend.ex_date.desc())
        .limit(limit)
    )
    rows = result.scalars().all()

    events = [
        DividendEvent(
            ex_date=r.ex_date,
            declared_date=r.declared_date,
            payment_date=r.payment_date,
            amount=float(r.amount) if r.amount is not None else None,
            is_suspended=r.is_suspended,
        )
        for r in rows
    ]
    return DividendHistoryResponse(symbol=sym, events=events)
