"""
News API router.

Step 24.6: serves news articles from the news_articles DB table.
Replaces the live-FMP endpoint that previously lived in dashboard.py.

Step 24.8+: enriched response includes related_securities — all preferred /
ETD / convertible tickers that belong to the same parent company as the
article's tagged common-stock symbols.

Endpoints
─────────
  GET /api/news   — paginated article list, filterable by section and symbol
"""

from __future__ import annotations

import logging
import math
from typing import Sequence

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.news_article import NewsArticle
from models.security import Security
from services.news_classifier import ALL_SECTIONS, SECTION_OTHER

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/news", tags=["news"])

_DEFAULT_LIMIT = 20
_MAX_LIMIT = 100


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------

class RelatedSecurity(BaseModel):
    symbol: str
    company_name: str
    security_type: str | None
    fi_type: str | None


class NewsItemResponse(BaseModel):
    id: int
    headline: str
    summary: str | None
    source_name: str | None
    source_url: str
    published_at: str | None
    tagged_symbols: list[str]
    publisher_section: str | None
    related_securities: list[RelatedSecurity]


class NewsPageResponse(BaseModel):
    total: int
    page: int
    limit: int
    pages: int
    data: list[NewsItemResponse]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _fetch_related(
    common_symbols: list[str],
    db: AsyncSession,
) -> dict[str, list[RelatedSecurity]]:
    """
    For a batch of common-stock symbols, return a mapping:
      common_symbol → list[RelatedSecurity]

    Queries the securities table for rows whose common_stock_symbol is in the
    given list, ordered by symbol so the chips appear in a stable order.
    """
    if not common_symbols:
        return {}

    stmt = (
        select(
            Security.symbol,
            Security.company_name,
            Security.security_type,
            Security.fi_type,
            Security.common_stock_symbol,
        )
        .where(Security.common_stock_symbol.in_(common_symbols))
        .order_by(Security.symbol)
    )
    rows = (await db.execute(stmt)).all()

    result: dict[str, list[RelatedSecurity]] = {}
    for row in rows:
        key = row.common_stock_symbol
        if key not in result:
            result[key] = []
        result[key].append(
            RelatedSecurity(
                symbol=row.symbol,
                company_name=row.company_name,
                security_type=row.security_type,
                fi_type=row.fi_type,
            )
        )
    return result


async def _resolve_symbol_filter(symbol: str, db: AsyncSession) -> str:
    """
    Accept either a preferred ticker or a parent common-stock ticker.

    News articles are stored against FMP's common-stock symbol tags, so when the
    UI passes a preferred ticker we translate it to Security.common_stock_symbol.
    """
    sym_upper = symbol.strip().upper()
    if not sym_upper:
        return sym_upper

    stmt = (
        select(Security.common_stock_symbol)
        .where(func.upper(Security.symbol) == sym_upper)
        .limit(1)
    )
    common_symbol = (await db.execute(stmt)).scalar_one_or_none()
    if isinstance(common_symbol, str) and common_symbol.strip():
        return common_symbol.strip().upper()
    return sym_upper


def _article_to_response(
    article: NewsArticle,
    related_map: dict[str, list[RelatedSecurity]],
) -> NewsItemResponse:
    pub = article.published_at.isoformat() if article.published_at else None
    tagged = list(article.tagged_symbols) if article.tagged_symbols else []

    # Collect all related securities across every tagged common symbol
    seen: set[str] = set()
    related: list[RelatedSecurity] = []
    for sym in tagged:
        for sec in related_map.get(sym, []):
            if sec.symbol not in seen:
                seen.add(sec.symbol)
                related.append(sec)

    return NewsItemResponse(
        id=article.id,
        headline=article.headline,
        summary=article.summary,
        source_name=article.source_name,
        source_url=article.source_url,
        published_at=pub,
        tagged_symbols=tagged,
        publisher_section=article.publisher_section,
        related_securities=related,
    )


# ---------------------------------------------------------------------------
# GET /api/news
# ---------------------------------------------------------------------------

@router.get("", response_model=NewsPageResponse)
async def get_news(
    response: Response,
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    limit: int = Query(_DEFAULT_LIMIT, ge=1, le=_MAX_LIMIT, description="Articles per page"),
    section: str | None = Query(
        None,
        description=(
            "Publisher section slug: seekingalpha, press_releases, analysis, youtube, other. "
            "Omit for all articles."
        ),
    ),
    symbol: str | None = Query(
        None,
        description="Filter to articles whose tagged_symbols array contains this ticker.",
    ),
    db: AsyncSession = Depends(get_db),
) -> NewsPageResponse:
    """
    Paginated list of news articles served from the news_articles table.

    Each article includes a `related_securities` list of all preferred stock,
    ETD, and convertible tickers whose parent company (common_stock_symbol)
    matches any of the article's tagged_symbols.

    Articles are fetched from FMP every 5 minutes by the fetch_news job.
    Called without params it returns the 20 most recent articles — backward
    compatible with the homepage /api/news?limit=10 call.
    """
    # Short cache so UI sees new articles soon after each fetch run.
    response.headers["Cache-Control"] = "max-age=60, stale-while-revalidate=30"

    # Validate section slug
    if section is not None:
        section_lower = section.strip().lower()
        if section_lower not in ALL_SECTIONS:
            valid = ", ".join(sorted(ALL_SECTIONS - {SECTION_OTHER})) + ", other"
            raise HTTPException(
                status_code=422,
                detail=f"Invalid section '{section}'. Valid values: {valid}",
            )
        section = section_lower

    # Build filter conditions
    conditions = []
    if section is not None:
        conditions.append(NewsArticle.publisher_section == section)
    if symbol is not None:
        sym_upper = await _resolve_symbol_filter(symbol, db)
        # Use .contains() — generates the @> operator, correct for varchar[].
        # .any() has a type-cast issue with ARRAY(String) columns.
        conditions.append(NewsArticle.tagged_symbols.contains([sym_upper]))

    # Count total
    count_stmt = select(func.count()).select_from(NewsArticle)
    if conditions:
        count_stmt = count_stmt.where(*conditions)
    total: int = (await db.execute(count_stmt)).scalar_one()

    # Fetch page
    offset = (page - 1) * limit
    data_stmt = (
        select(NewsArticle)
        .order_by(NewsArticle.published_at.desc())
        .offset(offset)
        .limit(limit)
    )
    if conditions:
        data_stmt = data_stmt.where(*conditions)

    articles: Sequence[NewsArticle] = (await db.execute(data_stmt)).scalars().all()

    # Collect all unique common symbols from this page to batch-fetch securities
    all_common_symbols: list[str] = []
    seen_syms: set[str] = set()
    for art in articles:
        for sym in (art.tagged_symbols or []):
            if sym not in seen_syms:
                seen_syms.add(sym)
                all_common_symbols.append(sym)

    related_map = await _fetch_related(all_common_symbols, db)

    pages = math.ceil(total / limit) if total > 0 else 1

    return NewsPageResponse(
        total=total,
        page=page,
        limit=limit,
        pages=pages,
        data=[_article_to_response(a, related_map) for a in articles],
    )
