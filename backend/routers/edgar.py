"""
SEC filings API router.

Provides a lightweight filings search endpoint used by the Security Detail page
preview section and the dedicated SEC Filings page.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.sec_filing_classification import SecFilingClassification
from models.security import Security
from services.fmp_service import FMPSECFiling, FMPService, FMPServiceError
from auth import require_tier

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/edgar", tags=["edgar"])

_SEC_GOV = "https://www.sec.gov"


def _normalize_sec_url(url: str | None) -> str:
    """
    Ensure SEC filing URLs always have the https://www.sec.gov hostname.
    FMP sometimes returns relative paths like /Archives/edgar/data/... 
    and sometimes full URLs — normalise so DB joins are reliable.
    """
    if not url:
        return ""
    url = url.strip()
    if url.startswith("/"):
        return _SEC_GOV + url
    return url


class FilingItemResponse(BaseModel):
    symbol: str
    cik: str | None
    filing_type: str | None
    filed_at: str | None
    accepted_at: str | None
    description: str | None
    edgar_url: str | None
    # Impact classification (populated when a classification exists in DB)
    classification_id: int | None = None
    impact_level: str | None = None
    impact_category: str | None = None
    impact_reason: str | None = None
    affected_preferred_tickers: list[str] | None = None
    expected_price_move: str | None = None
    matched_8k_items: list[str] | None = None
    classified_by: str | None = None


class FilingSearchResponse(BaseModel):
    query_symbol: str | None
    resolved_symbol: str
    company_name: str | None
    cik: str | None
    filings: list[FilingItemResponse]


def _get_fmp() -> FMPService:
    return FMPService()


def _filing_description(form_type: str | None) -> str | None:
    if not form_type:
        return None
    form = form_type.strip().upper()
    descriptions = {
        "8-K": "Current report",
        "10-K": "Annual report",
        "10-Q": "Quarterly report",
        "S-1": "Registration statement",
        "S-3": "Shelf registration",
        "424B5": "Prospectus supplement",
        "DEF 14A": "Proxy statement",
    }
    return descriptions.get(form, f"{form} filing")


async def _resolve_symbol(
    *,
    db: AsyncSession,
    symbol: str | None,
    cik: str | None,
) -> tuple[str, str | None, str | None]:
    """
    Return (resolved_symbol, company_name, cik).

    When given a preferred ticker, resolve to the parent common-stock symbol so
    issuer filings are returned instead of preferred issue-specific lookups.
    """
    if symbol:
        symbol_upper = symbol.strip().upper()
        stmt = (
            select(
                Security.common_stock_symbol,
                Security.company_name,
                Security.cik,
            )
            .where(func.upper(Security.symbol) == symbol_upper)
            .limit(1)
        )
        row = (await db.execute(stmt)).first()
        if row:
            resolved = (row.common_stock_symbol or symbol_upper).strip().upper()
            return resolved, row.company_name, row.cik

        stmt = (
            select(Security.company_name, Security.cik)
            .where(Security.common_stock_symbol == symbol_upper)
            .limit(1)
        )
        row = (await db.execute(stmt)).first()
        if row:
            return symbol_upper, row.company_name, row.cik

        return symbol_upper, None, None

    if cik:
        cik_clean = cik.strip().lstrip("0")
        stmt = (
            select(
                Security.common_stock_symbol,
                Security.symbol,
                Security.company_name,
                Security.cik,
            )
            .where(Security.cik == cik_clean)
            .limit(1)
        )
        row = (await db.execute(stmt)).first()
        if row:
            resolved = (row.common_stock_symbol or row.symbol).strip().upper()
            return resolved, row.company_name, row.cik
        raise HTTPException(status_code=404, detail=f"No security found for CIK {cik}")

    raise HTTPException(status_code=422, detail="Provide either symbol or cik.")


def _to_response_item(
    filing: FMPSECFiling,
    cls: SecFilingClassification | None = None,
) -> FilingItemResponse:
    filed_at = None
    if filing.filing_date:
        filed_at = filing.filing_date.isoformat()
    elif filing.accepted_date:
        filed_at = filing.accepted_date.date().isoformat()

    return FilingItemResponse(
        symbol=filing.symbol,
        cik=filing.cik,
        filing_type=filing.form_type,
        filed_at=filed_at,
        accepted_at=filing.accepted_date.isoformat() if filing.accepted_date else None,
        description=_filing_description(filing.form_type),
        edgar_url=_normalize_sec_url(filing.url),
        classification_id=cls.id if cls else None,
        impact_level=cls.impact_level if cls else None,
        impact_category=cls.impact_category if cls else None,
        impact_reason=cls.impact_reason if cls else None,
        affected_preferred_tickers=cls.affected_preferred_tickers if cls else None,
        expected_price_move=cls.expected_price_move if cls else None,
        matched_8k_items=cls.matched_8k_items if cls else None,
        classified_by=cls.classified_by if cls else None,
    )


@router.get("/filings", response_model=FilingSearchResponse)
async def get_filings(
    response: Response,
    symbol: str | None = Query(None, description="Security or common-stock ticker."),
    cik: str | None = Query(None, description="Issuer CIK."),
    type: str | None = Query(None, description="Optional filing form type, e.g. 8-K or 10-K."),
    limit: int = Query(20, ge=1, le=100, description="Maximum number of filings to return."),
    db: AsyncSession = Depends(get_db),
    _user=Depends(require_tier("pro")),
) -> FilingSearchResponse:
    response.headers["Cache-Control"] = "max-age=60, stale-while-revalidate=30"

    resolved_symbol, company_name, resolved_cik = await _resolve_symbol(
        db=db,
        symbol=symbol,
        cik=cik,
    )

    try:
        filings = _get_fmp().fetch_sec_filings(
            resolved_symbol,
            form_type=type,
            limit=max(limit, 20),
        )
    except FMPServiceError as exc:
        logger.warning("SEC filings fetch failed for %s: %s", resolved_symbol, exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    filings_sorted = sorted(
        filings,
        key=lambda filing: (
            filing.filing_date.isoformat() if filing.filing_date else "",
            filing.accepted_date.isoformat() if filing.accepted_date else "",
        ),
        reverse=True,
    )[:limit]

    cik_value = resolved_cik or next((filing.cik for filing in filings_sorted if filing.cik), None)

    # Load any pre-classified impact data for these filing URLs
    # Normalize all URLs first — FMP sometimes returns relative /Archives/... paths
    filing_urls = [_normalize_sec_url(f.url) for f in filings_sorted if f.url]
    classifications: dict[str, SecFilingClassification] = {}
    if filing_urls:
        cls_rows = await db.execute(
            select(SecFilingClassification).where(
                SecFilingClassification.filing_url.in_(filing_urls)
            )
        )
        for row in cls_rows.scalars().all():
            classifications[row.filing_url] = row

    return FilingSearchResponse(
        query_symbol=symbol.strip().upper() if symbol else None,
        resolved_symbol=resolved_symbol,
        company_name=company_name,
        cik=cik_value,
        filings=[
            _to_response_item(filing, classifications.get(_normalize_sec_url(filing.url or "")))
            for filing in filings_sorted
        ],
    )
