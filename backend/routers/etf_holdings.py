"""
ETF Holdings API router.

Milestone 22: Powers the ETF Holdings page. Holdings list, available dates, and date-range comparison.
"""

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import case, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_current_user, require_tier
from database import get_db
from models.calculated_metric import CalculatedMetric
from models.etf_holding import EtfHolding
from models.price import Price
from models.security import Security
from models.user import User

# Tracked preferred-stock ETFs with active data feeds (official-site scrapers only).
# Removed (FMP data unreliable): PSK, PFXF, PFFD, EPRF, PFFA, PFFV, PFFR, SPFF, PFLD
TRACKED_ETF_SYMBOLS = (
    "PFF", "PGX", "FPE", "PGF", "VRP",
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
    shares_prev: int | None = None  # Shares from the previous snapshot (for delta highlighting)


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
    search: str | None = Query(None, description="Filter by symbol or company name (case-insensitive)"),
    db: AsyncSession = Depends(get_db),
    _current_user: User = Depends(require_tier("pro")),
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

    # Find the previous snapshot date for delta highlighting
    r_prev = await db.execute(
        select(func.max(EtfHolding.snapshot_date)).where(
            EtfHolding.etf_symbol == normalized,
            EtfHolding.snapshot_date < snapshot_date,
        )
    )
    prev_snapshot_date: date | None = r_prev.scalar_one_or_none()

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

    # Subquery: previous snapshot shares keyed by (security_id, raw_ticker)
    # We alias EtfHolding as EtfPrev to join the prior date's rows
    EtfPrev = EtfHolding.__table__.alias("etf_prev")
    if prev_snapshot_date is not None:
        # For matched rows: join on security_id; for unmatched: join on raw_ticker
        # Use OR logic in ON clause — rows where neither condition applies get NULL shares_prev
        prev_join_cond = (
            (EtfPrev.c.etf_symbol == normalized)
            & (EtfPrev.c.snapshot_date == prev_snapshot_date)
            & (
                (
                    (EtfHolding.security_id.isnot(None))
                    & (EtfPrev.c.security_id == EtfHolding.security_id)
                )
                | (
                    (EtfHolding.security_id.is_(None))
                    & (EtfPrev.c.raw_ticker == EtfHolding.raw_ticker)
                    & (EtfPrev.c.security_id.is_(None))
                )
            )
        )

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
                EtfPrev.c.shares.label("shares_prev"),
            )
            .select_from(EtfHolding)
            .outerjoin(Security, Security.id == EtfHolding.security_id)
            .outerjoin(Price, Price.security_id == EtfHolding.security_id)
            .outerjoin(CalculatedMetric, CalculatedMetric.security_id == EtfHolding.security_id)
            .outerjoin(EtfPrev, prev_join_cond)
            .where(
                EtfHolding.etf_symbol == normalized,
                EtfHolding.snapshot_date == snapshot_date,
            )
        )
    else:
        # No previous date — include shares_prev as NULL literal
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
                literal(None).label("shares_prev"),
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

    if search:
        pattern = f"%{search}%"
        q = q.where(
            or_(
                resolved_symbol.ilike(pattern),
                resolved_name.ilike(pattern),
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
            shares_prev=int(row.shares_prev) if row.shares_prev is not None else None,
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
    _current_user: User = Depends(require_tier("pro")),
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


# ---------------------------------------------------------------------------
# Comparison endpoint (Step 22.6)
# ---------------------------------------------------------------------------

class CompareRow(BaseModel):
    symbol: str
    company_name: str
    sector: str | None
    change: Literal["added", "removed", "increased", "decreased", "unchanged"]
    shares_a: int | None   # shares on date_a (None if not present on that date)
    shares_b: int | None   # shares on date_b (None if not present on that date)
    shares_delta: int | None  # shares_b - shares_a (None when added/removed)
    weight_pct_b: float | None  # weight% on date_b (most recent) for context


class CompareResponse(BaseModel):
    etf_symbol: str
    date_a: date
    date_b: date
    added: int
    removed: int
    increased: int
    decreased: int
    unchanged: int
    data: list[CompareRow]


@router.get("/{etf_symbol}/compare", response_model=CompareResponse)
async def compare_etf_holdings(
    etf_symbol: str,
    date_a: date = Query(..., description="Earlier snapshot date (YYYY-MM-DD)"),
    date_b: date = Query(..., description="Later snapshot date (YYYY-MM-DD)"),
    db: AsyncSession = Depends(get_db),
    _current_user: User = Depends(require_tier("pro")),
) -> CompareResponse:
    """Compare ETF holdings between two snapshot dates.

    Returns every holding that appears on at least one of the two dates,
    classified as: added, removed, increased, decreased, or unchanged.
    Results are sorted: added first, then removed, then by absolute delta size.
    """
    normalized = _normalize_etf(etf_symbol)
    if not normalized:
        raise HTTPException(status_code=404, detail="ETF symbol not found. Must be one of the 14 tracked ETFs.")

    if date_a == date_b:
        raise HTTPException(status_code=400, detail="date_a and date_b must be different.")

    # Ensure date_a is the earlier date
    if date_a > date_b:
        date_a, date_b = date_b, date_a

    # Fetch both snapshots in a single query using FULL OUTER JOIN via two subqueries
    # Subquery A: holdings on date_a
    HoldingA = EtfHolding.__table__.alias("ha")
    HoldingB = EtfHolding.__table__.alias("hb")
    SecurityA = Security.__table__.alias("seca")
    SecurityB = Security.__table__.alias("secb")

    # We build two separate selects and merge in Python — simpler than a full outer join
    # with SQLAlchemy's async ORM.
    async def _fetch_snapshot(snap_date: date) -> dict[str, dict]:
        """Return {key: {symbol, company_name, sector, shares, weight_pct, security_id, raw_ticker}}"""
        r = await db.execute(
            select(
                case(
                    (Security.symbol.isnot(None), Security.symbol),
                    else_=EtfHolding.raw_ticker,
                ).label("symbol"),
                case(
                    (Security.company_name.isnot(None), Security.company_name),
                    else_=EtfHolding.raw_name,
                ).label("company_name"),
                case(
                    (Security.sector.isnot(None), Security.sector),
                    else_=None,
                ).label("sector"),
                EtfHolding.shares,
                EtfHolding.weight_pct,
                EtfHolding.security_id,
                EtfHolding.raw_ticker,
            )
            .select_from(EtfHolding)
            .outerjoin(Security, Security.id == EtfHolding.security_id)
            .where(
                EtfHolding.etf_symbol == normalized,
                EtfHolding.snapshot_date == snap_date,
            )
        )
        out: dict[str, dict] = {}
        for row in r.all():
            # Use security_id as key for matched, raw_ticker for unmatched
            key = f"sid:{row.security_id}" if row.security_id is not None else f"raw:{row.raw_ticker}"
            out[key] = {
                "symbol": row.symbol or "",
                "company_name": _truncate_company_name(row.company_name),
                "sector": row.sector,
                "shares": row.shares,
                "weight_pct": float(row.weight_pct) if row.weight_pct is not None else None,
            }
        return out

    snap_a = await _fetch_snapshot(date_a)
    snap_b = await _fetch_snapshot(date_b)

    all_keys = set(snap_a) | set(snap_b)
    rows: list[CompareRow] = []

    for key in all_keys:
        a = snap_a.get(key)
        b = snap_b.get(key)

        # Prefer the richer record for display fields (date_b for active, date_a for removed)
        display = b if b is not None else a
        assert display is not None

        shares_a = a["shares"] if a else None
        shares_b = b["shares"] if b else None

        if a is None:
            change: Literal["added", "removed", "increased", "decreased", "unchanged"] = "added"
            delta = None
        elif b is None:
            change = "removed"
            delta = None
        else:
            delta = (shares_b or 0) - (shares_a or 0)
            if delta > 0:
                change = "increased"
            elif delta < 0:
                change = "decreased"
            else:
                change = "unchanged"

        rows.append(
            CompareRow(
                symbol=display["symbol"],
                company_name=display["company_name"],
                sector=display["sector"],
                change=change,
                shares_a=shares_a,
                shares_b=shares_b,
                shares_delta=delta,
                weight_pct_b=b["weight_pct"] if b else None,
            )
        )

    # Sort: added first, removed second, then by abs(delta) desc, then by symbol
    order_map = {"added": 0, "removed": 1, "increased": 2, "decreased": 3, "unchanged": 4}
    rows.sort(key=lambda r: (order_map[r.change], -(abs(r.shares_delta) if r.shares_delta is not None else 0), r.symbol))

    return CompareResponse(
        etf_symbol=normalized,
        date_a=date_a,
        date_b=date_b,
        added=sum(1 for r in rows if r.change == "added"),
        removed=sum(1 for r in rows if r.change == "removed"),
        increased=sum(1 for r in rows if r.change == "increased"),
        decreased=sum(1 for r in rows if r.change == "decreased"),
        unchanged=sum(1 for r in rows if r.change == "unchanged"),
        data=rows,
    )


# ---------------------------------------------------------------------------
# Step 1.2: GET /api/etf-holdings/{etf_symbol}/holding-history/{symbol}
# ---------------------------------------------------------------------------

class HoldingHistoryPoint(BaseModel):
    date: str
    shares: int | None
    weight_pct: float | None
    market_value: float | None


class HoldingHistoryResponse(BaseModel):
    etf_symbol: str
    security_symbol: str
    data: list[HoldingHistoryPoint]


@router.get("/{etf_symbol}/holding-history/{symbol}", response_model=HoldingHistoryResponse)
async def get_holding_history(
    etf_symbol: str,
    symbol: str,
    db: AsyncSession = Depends(get_db),
    _current_user: User = Depends(require_tier("pro")),
) -> HoldingHistoryResponse:
    """Time-series of shares/weight/market_value for one security within one ETF."""
    normalized = _normalize_etf(etf_symbol)
    if not normalized:
        raise HTTPException(status_code=404, detail="ETF symbol not found.")

    sym = symbol.strip().upper()

    # Matched holdings store no raw_ticker (it's NULL), so we must compare
    # Security.symbol case-insensitively since preferred tickers use lowercase 'p'
    # (e.g. 'BApA' in securities vs 'BAPA' from the uppercase normalisation above).
    # Also include security_id so we can prefer matched rows when deduplicating.
    q = (
        select(
            EtfHolding.snapshot_date,
            EtfHolding.shares,
            EtfHolding.weight_pct,
            EtfHolding.market_value,
            EtfHolding.security_id,
        )
        .select_from(EtfHolding)
        .outerjoin(Security, Security.id == EtfHolding.security_id)
        .where(
            EtfHolding.etf_symbol == normalized,
            or_(
                func.upper(Security.symbol) == sym,
                EtfHolding.raw_ticker == sym,
            ),
        )
        .order_by(EtfHolding.snapshot_date.asc())
    )
    result = await db.execute(q)
    rows = result.all()

    if not rows:
        raise HTTPException(status_code=404, detail=f"No holdings found for {sym} in {normalized}.")

    # Deduplicate by date: if an old unmatched row (security_id=None) and a newer
    # matched row (security_id set) both exist for the same date, keep the matched one.
    seen: dict[str, Any] = {}
    for row in rows:
        d = row.snapshot_date.isoformat()
        if d not in seen or (row.security_id is not None and seen[d].security_id is None):
            seen[d] = row

    data = [
        HoldingHistoryPoint(
            date=d,
            shares=row.shares,
            weight_pct=float(row.weight_pct) if row.weight_pct is not None else None,
            market_value=float(row.market_value) if row.market_value is not None else None,
        )
        for d, row in sorted(seen.items())
    ]
    return HoldingHistoryResponse(etf_symbol=normalized, security_symbol=sym, data=data)


# ---------------------------------------------------------------------------
# Step 1.3: GET /api/etf-holdings/security/{symbol}  — cross-ETF view
# ---------------------------------------------------------------------------

class CrossEtfEntry(BaseModel):
    etf_symbol: str
    etf_name: str
    shares: int | None
    weight_pct: float | None
    shares_prev: int | None
    shares_delta: int | None
    latest_date: str


class CrossEtfResponse(BaseModel):
    security_symbol: str
    company_name: str
    etfs: list[CrossEtfEntry]


ETF_NAMES: dict[str, str] = {
    "PFF": "iShares Preferred & Income Securities ETF",
    "PGX": "Invesco Preferred ETF",
    "FPE": "First Trust Preferred Securities & Income ETF",
    "PGF": "Invesco Financial Preferred ETF",
    "VRP": "Invesco Variable Rate Preferred ETF",
}


@router.get("/security/{symbol}", response_model=CrossEtfResponse)
async def get_cross_etf_view(
    symbol: str,
    db: AsyncSession = Depends(get_db),
    _current_user: User = Depends(require_tier("pro")),
) -> CrossEtfResponse:
    """Cross-ETF view: position of a security across all 14 tracked ETFs."""
    sym = symbol.strip().upper()

    # For each ETF, get the latest snapshot date and that security's position.
    # Also grab the previous snapshot date shares for delta.

    # Subquery: latest snapshot date per ETF
    latest_per_etf_sq = (
        select(
            EtfHolding.etf_symbol,
            func.max(EtfHolding.snapshot_date).label("latest_date"),
        )
        .where(EtfHolding.etf_symbol.in_(TRACKED_ETF_SYMBOLS))
        .group_by(EtfHolding.etf_symbol)
        .subquery()
    )

    resolved_name = case(
        (Security.company_name.isnot(None), Security.company_name),
        else_=EtfHolding.raw_name,
    ).label("company_name")

    # Latest holdings for this symbol (case-insensitive match for preferred tickers like BApA)
    q_latest = (
        select(
            EtfHolding.etf_symbol,
            EtfHolding.shares,
            EtfHolding.weight_pct,
            EtfHolding.snapshot_date,
            resolved_name,
        )
        .select_from(EtfHolding)
        .join(latest_per_etf_sq, (latest_per_etf_sq.c.etf_symbol == EtfHolding.etf_symbol) & (latest_per_etf_sq.c.latest_date == EtfHolding.snapshot_date))
        .outerjoin(Security, Security.id == EtfHolding.security_id)
        .where(
            or_(
                func.upper(Security.symbol) == sym,
                EtfHolding.raw_ticker == sym,
            )
        )
    )
    result_latest = await db.execute(q_latest)
    latest_rows = {row.etf_symbol: row for row in result_latest.all()}

    if not latest_rows:
        raise HTTPException(status_code=404, detail=f"Symbol '{sym}' not found in any tracked ETF.")

    # Get company name (from first matched row)
    first_row = next(iter(latest_rows.values()))
    company_name = _truncate_company_name(first_row.company_name)

    # For each ETF that has this security, find the prev snapshot date and shares
    entries: list[CrossEtfEntry] = []
    for etf_sym, row in sorted(latest_rows.items()):
        # Prev snapshot for delta
        r_prev_date = await db.execute(
            select(func.max(EtfHolding.snapshot_date)).where(
                EtfHolding.etf_symbol == etf_sym,
                EtfHolding.snapshot_date < row.snapshot_date,
            )
        )
        prev_date = r_prev_date.scalar_one_or_none()

        shares_prev: int | None = None
        if prev_date is not None:
            r_prev = await db.execute(
                select(EtfHolding.shares)
                .select_from(EtfHolding)
                .outerjoin(Security, Security.id == EtfHolding.security_id)
                .where(
                    EtfHolding.etf_symbol == etf_sym,
                    EtfHolding.snapshot_date == prev_date,
                    or_(func.upper(Security.symbol) == sym, EtfHolding.raw_ticker == sym),
                )
            )
            prev_row = r_prev.first()
            shares_prev = prev_row[0] if prev_row else None

        shares_delta: int | None = None
        if row.shares is not None and shares_prev is not None:
            shares_delta = row.shares - shares_prev

        entries.append(
            CrossEtfEntry(
                etf_symbol=etf_sym,
                etf_name=ETF_NAMES.get(etf_sym, etf_sym),
                shares=row.shares,
                weight_pct=float(row.weight_pct) if row.weight_pct is not None else None,
                shares_prev=shares_prev,
                shares_delta=shares_delta,
                latest_date=row.snapshot_date.isoformat(),
            )
        )

    return CrossEtfResponse(security_symbol=sym, company_name=company_name, etfs=entries)


# ---------------------------------------------------------------------------
# Step 1.4: GET /api/etf-holdings/{etf_symbol}/changelog
# ---------------------------------------------------------------------------

class ChangelogSecurityEntry(BaseModel):
    symbol: str
    company_name: str
    shares: int | None
    shares_delta: int | None


class ChangelogDayEntry(BaseModel):
    date: str
    prev_date: str
    added: list[ChangelogSecurityEntry]
    removed: list[ChangelogSecurityEntry]
    top_increases: list[ChangelogSecurityEntry]
    top_decreases: list[ChangelogSecurityEntry]
    summary: dict[str, int]


class ChangelogResponse(BaseModel):
    etf_symbol: str
    entries: list[ChangelogDayEntry]


@router.get("/{etf_symbol}/changelog", response_model=ChangelogResponse)
async def get_etf_changelog(
    etf_symbol: str,
    days: int = Query(10, ge=1, le=30, description="Number of most-recent days to include"),
    db: AsyncSession = Depends(get_db),
    _current_user: User = Depends(require_tier("pro")),
) -> ChangelogResponse:
    """Daily changelog for an ETF: adds, removes, top increases/decreases per day."""
    normalized = _normalize_etf(etf_symbol)
    if not normalized:
        raise HTTPException(status_code=404, detail="ETF symbol not found.")

    # Get the N+1 most recent distinct snapshot dates (need N+1 to compare N pairs)
    r = await db.execute(
        select(EtfHolding.snapshot_date)
        .where(EtfHolding.etf_symbol == normalized)
        .distinct()
        .order_by(EtfHolding.snapshot_date.desc())
        .limit(days + 1)
    )
    all_dates = r.scalars().all()  # DESC order: newest first

    if len(all_dates) < 2:
        return ChangelogResponse(etf_symbol=normalized, entries=[])

    resolved_symbol = case(
        (Security.symbol.isnot(None), Security.symbol),
        else_=EtfHolding.raw_ticker,
    ).label("symbol")
    resolved_name = case(
        (Security.company_name.isnot(None), Security.company_name),
        else_=EtfHolding.raw_name,
    ).label("company_name")

    async def _fetch_snap(snap_date: date) -> dict[str, dict]:
        r2 = await db.execute(
            select(
                resolved_symbol,
                resolved_name,
                EtfHolding.shares,
                EtfHolding.security_id,
                EtfHolding.raw_ticker,
            )
            .select_from(EtfHolding)
            .outerjoin(Security, Security.id == EtfHolding.security_id)
            .where(
                EtfHolding.etf_symbol == normalized,
                EtfHolding.snapshot_date == snap_date,
            )
        )
        out: dict[str, dict] = {}
        for row in r2.all():
            key = f"sid:{row.security_id}" if row.security_id is not None else f"raw:{row.raw_ticker}"
            out[key] = {
                "symbol": row.symbol or "",
                "company_name": _truncate_company_name(row.company_name),
                "shares": row.shares,
            }
        return out

    entries: list[ChangelogDayEntry] = []

    # Compare pairs: (all_dates[0], all_dates[1]), (all_dates[1], all_dates[2]), ...
    for i in range(min(days, len(all_dates) - 1)):
        date_b = all_dates[i]      # newer
        date_a = all_dates[i + 1]  # older

        snap_b = await _fetch_snap(date_b)
        snap_a = await _fetch_snap(date_a)

        all_keys = set(snap_a) | set(snap_b)

        added_list: list[ChangelogSecurityEntry] = []
        removed_list: list[ChangelogSecurityEntry] = []
        increases: list[ChangelogSecurityEntry] = []
        decreases: list[ChangelogSecurityEntry] = []

        for key in all_keys:
            a = snap_a.get(key)
            b = snap_b.get(key)
            display = b if b is not None else a
            assert display is not None

            sym_str = display["symbol"]
            cname = display["company_name"]

            if a is None:
                added_list.append(ChangelogSecurityEntry(symbol=sym_str, company_name=cname, shares=b["shares"], shares_delta=None))
            elif b is None:
                removed_list.append(ChangelogSecurityEntry(symbol=sym_str, company_name=cname, shares=a["shares"], shares_delta=None))
            else:
                delta = (b["shares"] or 0) - (a["shares"] or 0)
                if delta > 0:
                    increases.append(ChangelogSecurityEntry(symbol=sym_str, company_name=cname, shares=b["shares"], shares_delta=delta))
                elif delta < 0:
                    decreases.append(ChangelogSecurityEntry(symbol=sym_str, company_name=cname, shares=b["shares"], shares_delta=delta))

        increases.sort(key=lambda x: -(x.shares_delta or 0))
        decreases.sort(key=lambda x: (x.shares_delta or 0))

        increased_shares = sum(e.shares_delta or 0 for e in increases)
        decreased_shares = abs(sum(e.shares_delta or 0 for e in decreases))
        entries.append(
            ChangelogDayEntry(
                date=date_b.isoformat(),
                prev_date=date_a.isoformat(),
                added=added_list,
                removed=removed_list,
                top_increases=increases[:10],
                top_decreases=decreases[:10],
                summary={
                    "added_count": len(added_list),
                    "removed_count": len(removed_list),
                    "increased_count": len(increases),
                    "decreased_count": len(decreases),
                    "increased_shares": increased_shares,
                    "decreased_shares": decreased_shares,
                },
            )
        )

    return ChangelogResponse(etf_symbol=normalized, entries=entries)
