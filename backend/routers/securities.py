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
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.calculated_metric import CalculatedMetric
from models.dividend import Dividend
from models.price import Price
from models.security import Security

# Columns that belong to Price table (rest are Security)
PRICE_COLUMNS = {"last", "change_pct"}
# Columns from calculated_metrics
CALC_COLUMNS = {
    "cy",
    "accumulated_dividend",
    "last_stripped",
    "par_stripped_pct",
    "cy_stripped",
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
}
DIVIDEND_COLUMNS = {"ex_dividend", "days_to_ex_dividend", "dividend"}

router = APIRouter(prefix="/api", tags=["securities"])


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
    par: float | None
    coupon: float | None
    annual_amount: float | None
    security_type: str | None
    rate_type: str | None = None
    exchange: str | None
    sector: str | None
    is_cumulative: bool
    frequency: int | None
    distribution_dates: str | None = None  # Step 19.5
    call_date: date | None = None
    maturity_date: date | None = None
    seniority: str | None = None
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

    stmt = (
        select(
            Security,
            Price,
            CalculatedMetric,
            next_dividend.c.ex_date.label("ex_dividend"),
            next_dividend.c.amount.label("dividend"),
        )
        .outerjoin(Price, Security.id == Price.security_id)
        .outerjoin(CalculatedMetric, Security.id == CalculatedMetric.security_id)
        .outerjoin(next_dividend, Security.id == next_dividend.c.security_id)
    )
    count_stmt = (
        select(func.count())
        .select_from(Security)
        .outerjoin(Price, Security.id == Price.security_id)
        .outerjoin(CalculatedMetric, Security.id == CalculatedMetric.security_id)
        .outerjoin(next_dividend, Security.id == next_dividend.c.security_id)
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
    if filter_model_json and filter_model_json.strip():
        try:
            filter_model = json.loads(filter_model_json)
            if isinstance(filter_model, dict) and filter_model:
                stmt, count_stmt = _apply_filter_model(
                    stmt,
                    count_stmt,
                    filter_model,
                    extra_columns={
                        "ex_dividend": next_dividend.c.ex_date,
                        "days_to_ex_dividend": next_dividend.c.ex_date,
                        "dividend": next_dividend.c.amount,
                    },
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

    # Build response with price and calculated data
    # Convert Decimal to float for JSON serialization (SQLAlchemy Numeric returns Decimal)
    def _to_float(v):
        return float(v) if v is not None else None

    data = []
    for sec, price, calc, ex_dividend, dividend_amount in rows:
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
        d.ex_dividend = ex_dividend
        d.days_to_ex_dividend = (ex_dividend - today).days if ex_dividend is not None else None
        d.dividend = _to_float(dividend_amount)
        data.append(d)

    pages = (total + limit - 1) // limit if total > 0 else 1

    return PaginatedSecuritiesResponse(
        total=total,
        page=page,
        limit=limit,
        pages=pages,
        data=data,
    )
