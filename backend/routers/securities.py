"""
Securities API router.

Step 7.1: GET /api/securities - returns securities from the database.
Step 9.9: Pagination (page, limit, sort, order, search).
Step 10.7: Server-side filtering via filter param (AG Grid filter model JSON).
"""

import json
from datetime import date

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.calculated_metric import CalculatedMetric
from models.credit_rating import CreditRating
from models.dividend import Dividend
from models.etf_holding import EtfHolding
from models.floating_rate_param import FloatingRateParam
from models.price import Price
from models.security import Security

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
    "fixed_spread",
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

router = APIRouter(prefix="/api", tags=["securities"])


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
    price_stale: bool = False
    cy: float | None = None  # Step 11.5: Current Yield from calculated_metrics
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
    fixed_spread: float | None = None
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


@router.get("/securities", response_model=PaginatedSecuritiesResponse)
async def get_securities(
    db: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    limit: int = Query(50, ge=1, le=200, description="Rows per page"),
    sort: str = Query("symbol", description="Column to sort by"),
    order: str = Query("asc", description="asc or desc"),
    search: str | None = Query(None, description="Filter by symbol or company name"),
    filter_model_json: str | None = Query(
        None, alias="filter", description="AG Grid filter model JSON"
    ),
) -> PaginatedSecuritiesResponse:
    """
    Return paginated securities from the database.

    Step 9.9: Pagination to avoid sending all ~700 rows at once.
    Step 10.2: Join prices for Last, Change% columns.
    Step 10.7: Server-side filtering via filter param.
    """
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

    # Apply AG Grid filter model (Step 10.7)
    _extra_filter_cols = {
        "ex_dividend": next_dividend.c.ex_date,
        "days_to_ex_dividend": next_dividend.c.ex_date,
        "dividend": next_dividend.c.amount,
        **_etf_extra_columns,
    }
    if filter_model_json and filter_model_json.strip():
        try:
            filter_model = json.loads(filter_model_json)
            if isinstance(filter_model, dict) and filter_model:
                stmt, count_stmt = _apply_filter_model(
                    stmt,
                    count_stmt,
                    filter_model,
                    extra_columns=_extra_filter_cols,
                )
        except json.JSONDecodeError:
            pass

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

    data = []
    for row in rows:
        # 7 base + 14 etf shares + 14 etf deltas = 35
        sec, price, calc, ex_dividend, dividend_amount, frp, cr, *etf_values = row
        etf_shares_list = etf_values[:14]
        etf_delta_list = etf_values[14:28] if len(etf_values) >= 28 else []
        d = SecurityResponse.model_validate(sec)
        d.last = _to_float(price.last) if price else None
        d.change_pct = _to_float(price.change_pct) if price else None
        d.price_stale = bool(
            price is None
            or latest_price_fetched_at is None
            or price.fetched_at is None
            or price.fetched_at < latest_price_fetched_at
        )
        d.cy = _to_float(calc.cy) if calc else None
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
            d.benchmark_rate = _to_float(frp.benchmark_rate)
            d.fixed_rate = _to_float(frp.fixed_rate)
            d.fixed_spread = _to_float(frp.fixed_spread)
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

    return PaginatedSecuritiesResponse(
        total=total,
        page=page,
        limit=limit,
        pages=pages,
        data=data,
    )
