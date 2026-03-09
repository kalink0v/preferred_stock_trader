"""
News API router.

Step 24.6: serves news articles from the news_articles DB table.
Replaces the live-FMP endpoint that previously lived in dashboard.py.

Step 24.8+: enriched response includes related_securities — all preferred /
ETD / convertible tickers that belong to the same parent company as the
article's tagged common-stock symbols.

Milestone 39.15-39.16: impact classification filter params added to
GET /api/news; new GET /api/news/market-moving convenience endpoint.

Milestone 39.27: GET /api/news/chart-markers — lightweight endpoint for
overlaying high-impact news events on the price chart.

Endpoints
─────────
  GET /api/news               — paginated article list, filterable by section, symbol, and impact
  GET /api/news/market-moving — high + medium impact articles only
  GET /api/news/chart-markers — price chart event markers for a given symbol/date range
"""

from __future__ import annotations

import logging
import math
from datetime import date, datetime, timezone
from typing import Sequence

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.news_article import NewsArticle
from models.security import Security
from services.news_classifier import ALL_SECTIONS, SECTION_OTHER

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/news", tags=["news"])

_DEFAULT_LIMIT = 20
_MAX_LIMIT = 100
_VALID_IMPACT_LEVELS = {"high", "medium", "low"}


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
    # Impact classification fields (null for unclassified articles)
    impact_level: str | None
    impact_category: str | None
    impact_reason: str | None
    affected_preferred_tickers: list[str]
    expected_price_move: str | None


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
        impact_level=article.impact_level,
        impact_category=article.impact_category,
        impact_reason=article.impact_reason,
        affected_preferred_tickers=list(article.affected_preferred_tickers or []),
        expected_price_move=article.expected_price_move,
    )


def _build_impact_conditions(
    impact: str | None,
    market_moving: bool,
) -> list:
    """
    Return SQLAlchemy filter conditions for impact filtering.
    market_moving=True is shorthand for impact=high,medium.
    impact param accepts comma-separated values: 'high', 'high,medium', etc.
    """
    conditions = []
    if market_moving:
        conditions.append(
            or_(
                NewsArticle.impact_level == "high",
                NewsArticle.impact_level == "medium",
            )
        )
    elif impact is not None:
        levels = [lvl.strip().lower() for lvl in impact.split(",") if lvl.strip()]
        invalid = [lvl for lvl in levels if lvl not in _VALID_IMPACT_LEVELS]
        if invalid:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid impact level(s): {invalid}. Valid values: high, medium, low",
            )
        if len(levels) == 1:
            conditions.append(NewsArticle.impact_level == levels[0])
        else:
            conditions.append(NewsArticle.impact_level.in_(levels))
    return conditions


# ---------------------------------------------------------------------------
# GET /api/news/market-moving  (must be defined BEFORE the "" route)
# ---------------------------------------------------------------------------

@router.get("/market-moving", response_model=NewsPageResponse)
async def get_market_moving_news(
    response: Response,
    page: int = Query(1, ge=1),
    limit: int = Query(_DEFAULT_LIMIT, ge=1, le=_MAX_LIMIT),
    symbol: str | None = Query(None, description="Filter by preferred or common-stock ticker."),
    db: AsyncSession = Depends(get_db),
) -> NewsPageResponse:
    """
    Returns only high and medium impact articles, most recent first.
    Convenience endpoint used by homepage and security detail page widgets.
    """
    response.headers["Cache-Control"] = "max-age=60, stale-while-revalidate=30"

    conditions = [
        or_(
            NewsArticle.impact_level == "high",
            NewsArticle.impact_level == "medium",
        )
    ]

    if symbol is not None:
        sym_upper = await _resolve_symbol_filter(symbol, db)
        conditions.append(NewsArticle.tagged_symbols.contains([sym_upper]))

    count_stmt = select(func.count()).select_from(NewsArticle).where(*conditions)
    total: int = (await db.execute(count_stmt)).scalar_one()

    offset = (page - 1) * limit
    data_stmt = (
        select(NewsArticle)
        .where(*conditions)
        .order_by(NewsArticle.published_at.desc())
        .offset(offset)
        .limit(limit)
    )
    articles: Sequence[NewsArticle] = (await db.execute(data_stmt)).scalars().all()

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


# ---------------------------------------------------------------------------
# GET /api/news/chart-markers  (39.27)
# ---------------------------------------------------------------------------

class ChartMarker(BaseModel):
    date: str               # YYYY-MM-DD — date-only, aligns with daily candle bars
    impact_level: str
    impact_category: str | None
    headline: str
    reason: str | None
    expected_price_move: str | None
    source_url: str
    source_name: str | None
    article_id: int
    affected_tickers: list[str]


class ChartMarkersResponse(BaseModel):
    markers: list[ChartMarker]


@router.get("/chart-markers", response_model=ChartMarkersResponse)
async def get_chart_markers(
    response: Response,
    symbol: str = Query(..., description="Preferred or common-stock ticker."),
    from_date: str | None = Query(None, description="ISO date (YYYY-MM-DD) lower bound (inclusive)."),
    to_date: str | None = Query(None, description="ISO date (YYYY-MM-DD) upper bound (inclusive)."),
    db: AsyncSession = Depends(get_db),
) -> ChartMarkersResponse:
    """
    Returns high-impact news articles for the given symbol formatted as chart
    event markers suitable for overlaying on a Lightweight Charts price chart.

    Only impact_level='high' articles are returned (the most actionable events).
    Date range is inclusive. If omitted, no date filter is applied.

    The `date` field is truncated to YYYY-MM-DD so it aligns with daily candle
    bar timestamps. When multiple articles share the same date they are all
    returned — the frontend merges them into a single marker with a count label.
    """
    response.headers["Cache-Control"] = "max-age=120, stale-while-revalidate=60"

    # Resolve preferred symbol to common-stock symbol for tagged_symbols lookup
    resolved_common = await _resolve_symbol_filter(symbol, db)
    sym_upper = symbol.strip().upper()

    # Build date bounds
    from_dt: datetime | None = None
    to_dt: datetime | None = None
    if from_date:
        try:
            from_dt = datetime.fromisoformat(from_date).replace(tzinfo=timezone.utc)
        except ValueError:
            raise HTTPException(status_code=422, detail=f"Invalid from_date format: {from_date!r}. Expected YYYY-MM-DD.")
    if to_date:
        try:
            # End of day for to_date
            parsed_to = date.fromisoformat(to_date)
            to_dt = datetime(parsed_to.year, parsed_to.month, parsed_to.day, 23, 59, 59, tzinfo=timezone.utc)
        except ValueError:
            raise HTTPException(status_code=422, detail=f"Invalid to_date format: {to_date!r}. Expected YYYY-MM-DD.")

    # Query: high-impact articles tagged with resolved common symbol OR
    # affected_preferred_tickers contains the exact preferred ticker
    base_symbol_condition = or_(
        NewsArticle.tagged_symbols.contains([resolved_common]),
        NewsArticle.affected_preferred_tickers.contains([sym_upper]),
    )
    conditions = [
        NewsArticle.impact_level == "high",
        base_symbol_condition,
    ]
    if from_dt is not None:
        conditions.append(NewsArticle.published_at >= from_dt)
    if to_dt is not None:
        conditions.append(NewsArticle.published_at <= to_dt)

    stmt = (
        select(NewsArticle)
        .where(*conditions)
        .order_by(NewsArticle.published_at.asc())
        .limit(100)
    )
    articles: Sequence[NewsArticle] = (await db.execute(stmt)).scalars().all()

    markers: list[ChartMarker] = []
    for art in articles:
        if art.published_at is None:
            continue
        # Truncate to date-only for chart alignment
        date_str = art.published_at.strftime("%Y-%m-%d")
        markers.append(
            ChartMarker(
                date=date_str,
                impact_level=art.impact_level or "high",
                impact_category=art.impact_category,
                headline=art.headline,
                reason=art.impact_reason,
                expected_price_move=art.expected_price_move,
                source_url=art.source_url,
                source_name=art.source_name,
                article_id=art.id,
                affected_tickers=list(art.affected_preferred_tickers or []),
            )
        )

    return ChartMarkersResponse(markers=markers)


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
    impact: str | None = Query(
        None,
        description="Filter by impact level(s). Comma-separated: 'high', 'medium', 'low', 'high,medium'.",
    ),
    market_moving: bool = Query(
        False,
        description="Shortcut for impact=high,medium. Returns only market-moving articles.",
    ),
    db: AsyncSession = Depends(get_db),
) -> NewsPageResponse:
    """
    Paginated list of news articles served from the news_articles table.

    Each article includes a `related_securities` list of all preferred stock,
    ETD, and convertible tickers whose parent company (common_stock_symbol)
    matches any of the article's tagged_symbols.

    Impact classification fields (impact_level, impact_category, impact_reason,
    affected_preferred_tickers, expected_price_move) are included in each article.
    Use ?impact=high or ?market_moving=true to filter by classification.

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
        conditions.append(NewsArticle.tagged_symbols.contains([sym_upper]))

    # Impact filter (raises 422 on invalid values)
    impact_conditions = _build_impact_conditions(impact, market_moving)
    conditions.extend(impact_conditions)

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
