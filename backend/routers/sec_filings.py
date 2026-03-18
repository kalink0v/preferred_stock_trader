"""
SEC filings feed API router.

Serves DB-backed classified SEC filing feeds without re-fetching from external
providers. Complements the issuer-specific `/api/edgar/filings` search route.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from auth import require_tier
from database import get_db
from services.sec_filings_feed import ImpactFeedRecord, fetch_impact_feed

router = APIRouter(prefix="/api/sec-filings", tags=["sec-filings"])

_DEFAULT_LIMIT = 50
_MAX_LIMIT = 100


class ImpactFeedItemResponse(BaseModel):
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
