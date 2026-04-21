"""
SEC filings feed API router.

Serves DB-backed classified SEC filing feeds without re-fetching from external
providers. Complements the issuer-specific `/api/edgar/filings` search route.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import require_tier
from database import get_db
from models.sec_filing_classification import SecFilingClassification
from models.security import Security
from services.sec_filings_feed import ImpactFeedRecord, fetch_impact_feed

router = APIRouter(prefix="/api/sec-filings", tags=["sec-filings"])

_DEFAULT_LIMIT = 50
_MAX_LIMIT = 100


class SecFilingRelatedSecurity(BaseModel):
    symbol: str
    company_name: str
    security_type: str | None
    fi_type: str | None


class SecFilingKeyDate(BaseModel):
    label: str
    date: str
    time: str | None = None


class SecFilingDetailResponse(BaseModel):
    id: int
    filing_url: str
    symbol: str
    form_type: str | None
    filing_date: str | None
    impact_level: str | None
    impact_category: str | None
    impact_reason: str | None
    affected_preferred_tickers: list[str]
    expected_price_move: str | None
    matched_8k_items: list[str]
    classified_by: str | None
    ai_summary: str | None
    trader_action: str | None
    common_price_impact: str | None
    preferred_price_impact: str | None
    # Structured facts (plan: sec-filing-summary-quality)
    listing_status: str | None = None
    key_dates: list[SecFilingKeyDate] | None = None
    tender_details: dict[str, str] | None = None
    filing_excerpt: str | None
    related_securities: list[SecFilingRelatedSecurity]


class ImpactFeedItemResponse(BaseModel):
    """Each item is a row in sec_filing_classifications; classification_id is always set."""

    classification_id: int
    symbol: str
    company_name: str | None
    filing_type: str | None
    title: str | None
    summary: str | None
    filing_date: str | None
    impact: str
    impact_level: str | None
    impact_category: str | None
    impact_reason: str | None
    edgar_url: str
    affected_preferred_tickers: list[str]
    expected_price_move: str | None
    matched_8k_items: list[str]
    classified_by: str | None


class ImpactFeedResponse(BaseModel):
    total: int
    limit: int
    offset: int
    filings: list[ImpactFeedItemResponse]


def _format_title(record: ImpactFeedRecord) -> str | None:
    filing = record.filing
    category = (filing.impact_category or "").replace("_", " ").strip()
    if filing.form_type and category:
        return f"{filing.form_type}: {category.title()}"
    if filing.form_type:
        return filing.form_type
    return category.title() or None


def _to_response_item(record: ImpactFeedRecord) -> ImpactFeedItemResponse:
    filing = record.filing
    impact = filing.impact_level or "medium"
    return ImpactFeedItemResponse(
        classification_id=filing.id,
        symbol=filing.symbol,
        company_name=record.company_name,
        filing_type=filing.form_type,
        title=_format_title(record),
        summary=filing.impact_reason,
        filing_date=filing.filing_date,
        impact=impact,
        impact_level=filing.impact_level,
        impact_category=filing.impact_category,
        impact_reason=filing.impact_reason,
        edgar_url=filing.filing_url,
        affected_preferred_tickers=list(filing.affected_preferred_tickers or []),
        expected_price_move=filing.expected_price_move,
        matched_8k_items=list(filing.matched_8k_items or []),
        classified_by=filing.classified_by,
    )


@router.get("/impact-feed", response_model=ImpactFeedResponse)
async def get_impact_feed(
    response: Response,
    limit: int = Query(
        _DEFAULT_LIMIT,
        ge=1,
        le=_MAX_LIMIT,
        description="Maximum number of filings to return.",
    ),
    offset: int = Query(
        0,
        ge=0,
        description="Number of filings to skip for pagination.",
    ),
    db: AsyncSession = Depends(get_db),
    _user=Depends(require_tier("pro")),
) -> ImpactFeedResponse:
    """
    Return the latest medium/high impact SEC filing classifications.
    """
    response.headers["Cache-Control"] = "max-age=60, stale-while-revalidate=30"

    total, records = await fetch_impact_feed(db=db, limit=limit, offset=offset)
    return ImpactFeedResponse(
        total=total,
        limit=limit,
        offset=offset,
        filings=[_to_response_item(record) for record in records],
    )


# ---------------------------------------------------------------------------
# GET /api/sec-filings/{id}  — public detail page endpoint
# Must be defined AFTER all literal path routes to avoid shadowing them.
# ---------------------------------------------------------------------------

@router.get("/{filing_id}", response_model=SecFilingDetailResponse)
async def get_sec_filing(
    filing_id: int,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> SecFilingDetailResponse:
    """
    Public endpoint — no auth required.

    Returns the full detail for a single SEC filing classification including
    AI-generated summary, trader action, and price impact fields.
    Returns 404 if the filing is not found.
    """
    response.headers["Cache-Control"] = "max-age=300, stale-while-revalidate=60"

    stmt = select(SecFilingClassification).where(SecFilingClassification.id == filing_id)
    filing: SecFilingClassification | None = (await db.execute(stmt)).scalar_one_or_none()

    if filing is None:
        raise HTTPException(status_code=404, detail="Filing not found")

    # Resolve related preferred securities from the filing's common-stock symbol
    sym_upper = filing.symbol.strip().upper() if filing.symbol else ""
    related: list[SecFilingRelatedSecurity] = []
    if sym_upper:
        sec_stmt = (
            select(
                Security.symbol,
                Security.company_name,
                Security.security_type,
                Security.fi_type,
            )
            .where(
                or_(
                    func.upper(Security.common_stock_symbol) == sym_upper,
                    func.upper(Security.symbol) == sym_upper,
                )
            )
            .order_by(Security.symbol)
        )
        rows = (await db.execute(sec_stmt)).all()
        seen: set[str] = set()
        for row in rows:
            if row.symbol not in seen:
                seen.add(row.symbol)
                related.append(
                    SecFilingRelatedSecurity(
                        symbol=row.symbol,
                        company_name=row.company_name,
                        security_type=row.security_type,
                        fi_type=row.fi_type,
                    )
                )

    # Truncate filing excerpt to 2000 chars for the API response — enough context
    # for users to verify the AI analysis without returning the full cached text.
    excerpt = (filing.filing_content_cache or "").strip()
    excerpt = excerpt[:2000] if excerpt else None

    # Coerce JSONB key_dates into validated pydantic objects; tolerate legacy
    # rows where the array may contain loose dicts or missing labels.
    key_dates_raw = filing.key_dates or None
    key_dates_out: list[SecFilingKeyDate] | None = None
    if isinstance(key_dates_raw, list) and key_dates_raw:
        key_dates_out = []
        for entry in key_dates_raw:
            if not isinstance(entry, dict):
                continue
            label = str(entry.get("label") or "Date").strip()
            date = str(entry.get("date") or "").strip()
            if not date:
                continue
            time = entry.get("time")
            key_dates_out.append(
                SecFilingKeyDate(
                    label=label,
                    date=date,
                    time=str(time).strip() if isinstance(time, str) and time.strip() else None,
                )
            )
        if not key_dates_out:
            key_dates_out = None

    tender_details_raw = filing.tender_details or None
    tender_details_out: dict[str, str] | None = None
    if isinstance(tender_details_raw, dict) and tender_details_raw:
        tender_details_out = {
            str(k): str(v)
            for k, v in tender_details_raw.items()
            if v not in (None, "", "null")
        } or None

    return SecFilingDetailResponse(
        id=filing.id,
        filing_url=filing.filing_url,
        symbol=filing.symbol,
        form_type=filing.form_type,
        filing_date=filing.filing_date,
        impact_level=filing.impact_level,
        impact_category=filing.impact_category,
        impact_reason=filing.impact_reason,
        affected_preferred_tickers=list(filing.affected_preferred_tickers or []),
        expected_price_move=filing.expected_price_move,
        matched_8k_items=list(filing.matched_8k_items or []),
        classified_by=filing.classified_by,
        ai_summary=filing.ai_summary,
        trader_action=filing.trader_action,
        common_price_impact=filing.common_price_impact,
        preferred_price_impact=filing.preferred_price_impact,
        listing_status=filing.listing_status,
        key_dates=key_dates_out,
        tender_details=tender_details_out,
        filing_excerpt=excerpt or None,
        related_securities=related,
    )
