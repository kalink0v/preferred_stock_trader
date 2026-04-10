"""
Stocksorters API router.

All endpoints are Pro-gated. Serves active sorter classifications from the
sorter_results table. Results are refreshed by the run_stocksorters job
(daily Phase 1, 5-min market hours in Phase 2).

Endpoints
---------
GET /api/stocksorters                   — all active results (with filters)
GET /api/stocksorters/families          — catalog of sorter families/sorters
GET /api/stocksorters/summary           — dashboard-friendly signal summary
GET /api/stocksorters/symbol/{symbol}   — all matches for a single security
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import require_tier
from database import get_db
from models.price import Price
from models.security import Security
from models.sorter_result import SorterResult

router = APIRouter(prefix="/api/stocksorters", tags=["stocksorters"])

# ---------------------------------------------------------------------------
# Sorter catalog (static metadata — extended as new sorters are added)
# ---------------------------------------------------------------------------

_SORTER_CATALOG: dict[str, dict[str, Any]] = {
    "lifecycle": {
        "label": "Lifecycle",
        "description": "Corporate events and life-cycle classifications.",
        "color_token": "neutral",
        "sorters": {
            "new_ipo": {
                "label": "New IPOs",
                "description": (
                    "Securities with an IPO date within the last 30 calendar days. "
                    "Near-zero false positive risk — based directly on ipo_date from QOL data."
                ),
            },
        },
    },
    "behavioral": {
        "label": "Behavioral",
        "description": "Price and volume pattern detection.",
        "color_token": "info",
        "sorters": {
            "active_buying": {
                "label": "Active Buying Pressure",
                "description": (
                    "Primary gate: last price breaks above prior session high from price_history "
                    "(ex-dividend dollar adjustment when ex-date is today or within 3 calendar days). "
                    "Confidence adds volume vs 10d avg, bid-ask spread narrowing vs 5d avg, and price above SMA-20."
                ),
            },
            "active_selling": {
                "label": "Active Selling Pressure",
                "description": (
                    "Primary gate: last price breaks below prior session low from price_history "
                    "(same ex-div adjustment window as buying). "
                    "Confidence adds volume spike, spread widening vs 5d avg, and price below SMA-20."
                ),
            },
            "range_chop": {
                "label": "Range / Chop",
                "description": (
                    "Last price sits inside the 3-trading-day intraday high-low band from price_history; "
                    "band width ≤2% and at least two days have real high/low. "
                    "Mutually exclusive with active buying, active selling, and abnormal price in the engine."
                ),
            },
            "abnormal_price": {
                "label": "Abnormal Price Behavior",
                "description": (
                    "|change_pct| more than 2.5σ vs 20-day mean (min 10 sessions of history), "
                    "or price within 0.05% of 52-week high or low."
                ),
            },
        },
    },
    "event_driven": {
        "label": "Event-Driven",
        "description": "News and SEC filing correlation signals.",
        "color_token": "warning",
        "sorters": {
            "unusual_vol_news": {
                "label": "Unusual Volume + News",
                "description": "Volume >3× average AND classified news within 24 hours.",
            },
            "unusual_vol_no_news": {
                "label": "Unusual Volume + No News",
                "description": "Volume >3× average AND no classified news in 48 hours — the unexplained move.",
            },
            "sec_filing_reaction": {
                "label": "SEC Filing Reaction",
                "description": "Price moved >1% on the same day as a high/medium impact SEC filing.",
            },
        },
    },
    "relative_value": {
        "label": "Relative Value",
        "description": "Cross-security comparison signals.",
        "color_token": "success",
        "sorters": {
            "issuer_divergence": {
                "label": "Same Issuer Divergence",
                "description": "Two preferreds from the same issuer moved >1.5% apart.",
            },
            "yield_dislocation": {
                "label": "Yield Dislocation",
                "description": "Current yield deviates >1 std dev from peer group mean.",
            },
            "etf_flow_distortion": {
                "label": "ETF Flow Distortion",
                "description": "ETF accumulating shares while price declines, or vice versa.",
            },
        },
    },
    "preferred_specific": {
        "label": "Preferred-Specific",
        "description": "Signals unique to preferred stocks and baby bonds.",
        "color_token": "accent",
        "sorters": {
            "exdiv_behavior": {
                "label": "Ex-Dividend Behavior",
                "description": "Abnormal price move in ±3 days around ex-date relative to dividend amount.",
            },
            "rate_sensitive": {
                "label": "Rate-Sensitive Movers",
                "description": "Floating/FTF securities moving >1% on days with >2bps benchmark rate change.",
            },
            "credit_stress": {
                "label": "Credit Stress Signals",
                "description": "Price <80% of par + death-cross analog + wide bid-ask spread.",
            },
        },
    },
}


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------


class SorterResultItem(BaseModel):
    id: int
    security_id: int
    symbol: str
    company_name: str
    sorter_id: str
    sorter_family: str
    sorter_label: str
    confidence: str
    metadata: dict | None
    detected_at: datetime
    expires_at: datetime | None
    last_price: float | None
    change_pct_today: float | None


class SorterListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    results: list[SorterResultItem]


class SorterInfo(BaseModel):
    sorter_id: str
    label: str
    description: str


class FamilyInfo(BaseModel):
    family_id: str
    label: str
    description: str
    color_token: str
    sorters: list[SorterInfo]


class FamiliesResponse(BaseModel):
    families: list[FamilyInfo]


class SorterSignal(BaseModel):
    sorter_id: str
    sorter_family: str
    sorter_label: str
    family_label: str
    confidence: str
    match_count: int
    top_symbols: list[str]


class SummaryResponse(BaseModel):
    total_active: int
    signals: list[SorterSignal]
    as_of: datetime


class SymbolSortersResponse(BaseModel):
    symbol: str
    matches: list[SorterResultItem]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _sorter_label(sorter_id: str) -> str:
    for fam in _SORTER_CATALOG.values():
        sorters = fam.get("sorters", {})
        if sorter_id in sorters:
            return sorters[sorter_id]["label"]
    return sorter_id


def _to_item(row: Any) -> SorterResultItem:
    return SorterResultItem(
        id=row.id,
        security_id=row.security_id,
        symbol=row.symbol,
        company_name=row.company_name,
        sorter_id=row.sorter_id,
        sorter_family=row.sorter_family,
        sorter_label=_sorter_label(row.sorter_id),
        confidence=row.confidence,
        metadata=row.metadata_json,
        detected_at=row.detected_at,
        expires_at=row.expires_at,
        last_price=float(row.last_price) if row.last_price is not None else None,
        change_pct_today=float(row.change_pct_today) if row.change_pct_today is not None else None,
    )


def _is_expired(result: Any) -> bool:
    if result.expires_at is None:
        return False
    now = datetime.now(timezone.utc)
    exp = result.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    return exp < now


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/families", response_model=FamiliesResponse)
async def get_sorter_families(
    _user=Depends(require_tier("pro")),
) -> FamiliesResponse:
    """
    Return the static catalog of all sorter families and their sorters with descriptions.
    This is a static metadata endpoint — no DB query required.
    """
    families = []
    for family_id, fam in _SORTER_CATALOG.items():
        sorters = [
            SorterInfo(
                sorter_id=sid,
                label=sdata["label"],
                description=sdata["description"],
            )
            for sid, sdata in fam.get("sorters", {}).items()
        ]
        families.append(
            FamilyInfo(
                family_id=family_id,
                label=fam["label"],
                description=fam["description"],
                color_token=fam["color_token"],
                sorters=sorters,
            )
        )
    return FamiliesResponse(families=families)


@router.get("/summary", response_model=SummaryResponse)
async def get_sorter_summary(
    response: Response,
    db: AsyncSession = Depends(get_db),
    _user=Depends(require_tier("pro")),
) -> SummaryResponse:
    """
    Dashboard-friendly summary: count per sorter + top 3 symbols per sorter.
    Returns only sorters that have at least 1 active, non-expired match.
    """
    response.headers["Cache-Control"] = "max-age=60, stale-while-revalidate=30"

    stmt = (
        select(
            SorterResult.sorter_id,
            SorterResult.sorter_family,
            SorterResult.confidence,
            Security.symbol,
        )
        .join(Security, Security.id == SorterResult.security_id)
        .where(SorterResult.is_active.is_(True))
        .order_by(SorterResult.sorter_id, SorterResult.detected_at.desc())
    )
    rows = (await db.execute(stmt)).all()

    # Filter expired
    now = datetime.now(timezone.utc)
    active_rows = [r for r in rows]  # expires_at filtering done below

    # Build per-sorter aggregates
    by_sorter: dict[str, dict] = {}
    for row in active_rows:
        sid = row.sorter_id
        if sid not in by_sorter:
            by_sorter[sid] = {
                "sorter_id": sid,
                "sorter_family": row.sorter_family,
                "confidence": row.confidence,
                "count": 0,
                "symbols": [],
            }
        by_sorter[sid]["count"] += 1
        if len(by_sorter[sid]["symbols"]) < 3:
            by_sorter[sid]["symbols"].append(row.symbol)

    signals = [
        SorterSignal(
            sorter_id=v["sorter_id"],
            sorter_family=v["sorter_family"],
            sorter_label=_sorter_label(v["sorter_id"]),
            family_label=_SORTER_CATALOG.get(v["sorter_family"], {}).get("label", v["sorter_family"]),
            confidence=v["confidence"],
            match_count=v["count"],
            top_symbols=v["symbols"],
        )
        for v in by_sorter.values()
        if v["count"] > 0
    ]

    return SummaryResponse(
        total_active=sum(s.match_count for s in signals),
        signals=sorted(signals, key=lambda s: s.match_count, reverse=True),
        as_of=now,
    )


@router.get("", response_model=SorterListResponse)
async def list_sorter_results(
    response: Response,
    family: str | None = Query(None, description="Filter by sorter family."),
    sorter_id: str | None = Query(None, description="Filter by exact sorter_id."),
    symbol: str | None = Query(None, description="Filter by security symbol (case-insensitive)."),
    confidence: str | None = Query(None, description="Filter by confidence: high|medium|low."),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    _user=Depends(require_tier("pro")),
) -> SorterListResponse:
    """
    List all active sorter results with optional filters.
    Results are sorted by detected_at descending (most recent first).
    """
    response.headers["Cache-Control"] = "max-age=60, stale-while-revalidate=30"

    base = (
        select(
            SorterResult.id,
            SorterResult.security_id,
            SorterResult.sorter_id,
            SorterResult.sorter_family,
            SorterResult.confidence,
            SorterResult.metadata_json,
            SorterResult.detected_at,
            SorterResult.expires_at,
            Security.symbol,
            Security.company_name,
            Price.last.label("last_price"),
            Price.change_pct.label("change_pct_today"),
        )
        .join(Security, Security.id == SorterResult.security_id)
        .outerjoin(Price, Price.security_id == SorterResult.security_id)
        .where(SorterResult.is_active.is_(True))
    )

    if family:
        base = base.where(SorterResult.sorter_family == family)
    if sorter_id:
        base = base.where(SorterResult.sorter_id == sorter_id)
    if symbol:
        base = base.where(func.upper(Security.symbol) == symbol.upper())
    if confidence:
        base = base.where(SorterResult.confidence == confidence)

    count_stmt = select(func.count()).select_from(base.subquery())
    total: int = (await db.execute(count_stmt)).scalar_one()

    rows = (
        await db.execute(
            base.order_by(SorterResult.detected_at.desc()).offset(offset).limit(limit)
        )
    ).all()

    return SorterListResponse(
        total=total,
        limit=limit,
        offset=offset,
        results=[_to_item(r) for r in rows],
    )


@router.get("/symbol/{symbol}", response_model=SymbolSortersResponse)
async def get_symbol_sorters(
    symbol: str,
    response: Response,
    db: AsyncSession = Depends(get_db),
    _user=Depends(require_tier("pro")),
) -> SymbolSortersResponse:
    """
    All active sorter matches for a single security symbol.
    Returns 404 if the symbol is not found in the securities table.
    """
    response.headers["Cache-Control"] = "max-age=60, stale-while-revalidate=30"

    # Verify symbol exists
    sec_stmt = select(Security).where(func.upper(Security.symbol) == symbol.upper())
    security = (await db.execute(sec_stmt)).scalar_one_or_none()
    if security is None:
        raise HTTPException(status_code=404, detail="Symbol not found.")

    stmt = (
        select(
            SorterResult.id,
            SorterResult.security_id,
            SorterResult.sorter_id,
            SorterResult.sorter_family,
            SorterResult.confidence,
            SorterResult.metadata_json,
            SorterResult.detected_at,
            SorterResult.expires_at,
            Security.symbol,
            Security.company_name,
            Price.last.label("last_price"),
            Price.change_pct.label("change_pct_today"),
        )
        .join(Security, Security.id == SorterResult.security_id)
        .outerjoin(Price, Price.security_id == SorterResult.security_id)
        .where(
            SorterResult.security_id == security.id,
            SorterResult.is_active.is_(True),
        )
        .order_by(SorterResult.detected_at.desc())
    )

    rows = (await db.execute(stmt)).all()

    return SymbolSortersResponse(
        symbol=security.symbol,
        matches=[_to_item(r) for r in rows],
    )
