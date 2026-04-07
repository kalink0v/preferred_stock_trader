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
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.news_article import NewsArticle
from models.sec_filing_classification import SecFilingClassification
from models.security import Security
from services.news_classifier import ALL_SECTIONS, SECTION_OTHER, SECTION_PRESS_RELEASES
from auth import require_tier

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


class NewsDetailResponse(BaseModel):
    id: int
    headline: str
    summary: str | None
    source_name: str | None
    source_url: str
    published_at: str | None
    tagged_symbols: list[str]
    publisher_section: str | None
    related_securities: list[RelatedSecurity]
    impact_level: str | None
    impact_category: str | None
    impact_reason: str | None
    affected_preferred_tickers: list[str]
    expected_price_move: str | None
    ai_summary: str | None
    trader_action: str | None
    common_price_impact: str | None
    preferred_price_impact: str | None
    article_content: str | None
    classified_by: str | None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _fetch_related(
    tag_symbols: list[str],
    db: AsyncSession,
) -> dict[str, list[RelatedSecurity]]:
    """
    For symbols that appear in article tagged_symbols (common or preferred),
    return a mapping tag (uppercase) → list[RelatedSecurity].

    Matches securities where common_stock_symbol or symbol is in the tag set
    so preferred-only issuers (NULL common) still resolve for chips.
    """
    if not tag_symbols:
        return {}

    upper_list = sorted({s.strip().upper() for s in tag_symbols if s and s.strip()})
    if not upper_list:
        return {}

    stmt = (
        select(
            Security.symbol,
            Security.company_name,
            Security.security_type,
            Security.fi_type,
            Security.common_stock_symbol,
        )
        .where(
            or_(
                and_(
                    Security.common_stock_symbol.isnot(None),
                    func.upper(Security.common_stock_symbol).in_(upper_list),
                ),
                func.upper(Security.symbol).in_(upper_list),
            )
        )
        .order_by(Security.symbol)
    )
    rows = (await db.execute(stmt)).all()

    result: dict[str, list[RelatedSecurity]] = {}
    for row in rows:
        rs = RelatedSecurity(
            symbol=row.symbol,
            company_name=row.company_name,
            security_type=row.security_type,
            fi_type=row.fi_type,
        )
        if row.common_stock_symbol:
            k = row.common_stock_symbol.strip().upper()
            result.setdefault(k, []).append(rs)
        sk = row.symbol.strip().upper()
        result.setdefault(sk, []).append(rs)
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

    # Collect all related securities across every tagged symbol (common or preferred)
    seen: set[str] = set()
    related: list[RelatedSecurity] = []
    for sym in tagged:
        key = sym.strip().upper() if sym else ""
        if not key:
            continue
        for sec in related_map.get(key, []):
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
    _user=Depends(require_tier("pro")),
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
# GET /api/news/chart-markers  (39.27, extended in 39.40 for SEC filings)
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
    article_id: int         # news article id, or negative SEC filing classification id
    affected_tickers: list[str]
    # Phase 11: source type differentiation
    source_type: str        # "news" or "sec_filing"
    form_type: str | None   # e.g. "8-K", "424B5" — null for news markers


class ChartMarkersResponse(BaseModel):
    markers: list[ChartMarker]


@router.get("/chart-markers", response_model=ChartMarkersResponse)
async def get_chart_markers(
    response: Response,
    symbol: str = Query(..., description="Preferred or common-stock ticker."),
    from_date: str | None = Query(None, description="ISO date (YYYY-MM-DD) lower bound (inclusive)."),
    to_date: str | None = Query(None, description="ISO date (YYYY-MM-DD) upper bound (inclusive)."),
    db: AsyncSession = Depends(get_db),
    _user=Depends(require_tier("pro")),
) -> ChartMarkersResponse:
    """
    Returns high-impact event markers for the given symbol formatted for
    overlaying on a Lightweight Charts price chart.

    Includes both news articles (impact_level='high') and SEC filing
    classifications (impact_level='high'), distinguished by source_type.

    News markers are limited to press-release wire services
    (publisher_section='press_releases'); analysis and opinion sources are
    excluded. SEC filing markers are unchanged.

    Only impact_level='high' events are returned (the most actionable).
    Date range is inclusive. If omitted, no date filter is applied.

    The `date` field is truncated to YYYY-MM-DD so it aligns with daily candle
    bar timestamps. Multiple events on the same date are all returned — the
    frontend merges them into a single marker with a count label.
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
            parsed_to = date.fromisoformat(to_date)
            to_dt = datetime(parsed_to.year, parsed_to.month, parsed_to.day, 23, 59, 59, tzinfo=timezone.utc)
        except ValueError:
            raise HTTPException(status_code=422, detail=f"Invalid to_date format: {to_date!r}. Expected YYYY-MM-DD.")

    # ── Query 1: high-impact + earnings-coverage news articles ───────────────
    # Include "high" always, plus "medium" for earnings_coverage / earnings_transcript
    # categories (these are important for preferred holders but not as urgent as
    # dividend cuts or downgrades, so they were classified medium).
    _EARNINGS_CATEGORIES = ("earnings_coverage", "earnings_transcript")
    base_symbol_condition = or_(
        NewsArticle.tagged_symbols.contains([resolved_common]),
        NewsArticle.affected_preferred_tickers.contains([sym_upper]),
    )
    news_conditions = [
        or_(
            NewsArticle.impact_level == "high",
            and_(
                NewsArticle.impact_level == "medium",
                NewsArticle.impact_category.in_(_EARNINGS_CATEGORIES),
            ),
        ),
        NewsArticle.publisher_section == SECTION_PRESS_RELEASES,
        base_symbol_condition,
    ]
    if from_dt is not None:
        news_conditions.append(NewsArticle.published_at >= from_dt)
    if to_dt is not None:
        news_conditions.append(NewsArticle.published_at <= to_dt)

    news_stmt = (
        select(NewsArticle)
        .where(*news_conditions)
        .order_by(NewsArticle.published_at.asc())
        .limit(100)
    )
    articles = (await db.execute(news_stmt)).scalars().all()

    markers: list[ChartMarker] = []
    for art in articles:
        if art.published_at is None:
            continue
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
                source_type="news",
                form_type=None,
            )
        )

    # ── Query 2: high-impact + earnings-coverage SEC filing classifications ───
    sec_symbol_condition = or_(
        SecFilingClassification.symbol == resolved_common,
        SecFilingClassification.affected_preferred_tickers.contains([sym_upper]),
    )
    sec_conditions = [
        or_(
            SecFilingClassification.impact_level == "high",
            and_(
                SecFilingClassification.impact_level == "medium",
                SecFilingClassification.impact_category.in_(_EARNINGS_CATEGORIES),
            ),
        ),
        sec_symbol_condition,
    ]
    # filing_date is stored as "YYYY-MM-DD" string — compare lexicographically
    if from_date:
        sec_conditions.append(SecFilingClassification.filing_date >= from_date)
    if to_date:
        sec_conditions.append(SecFilingClassification.filing_date <= to_date)

    sec_stmt = (
        select(SecFilingClassification)
        .where(*sec_conditions)
        .order_by(SecFilingClassification.filing_date.asc())
        .limit(100)
    )
    sec_filings = (await db.execute(sec_stmt)).scalars().all()

    for filing in sec_filings:
        if not filing.filing_date:
            continue
        # Format category as readable headline: "8-K: Material Agreement Termination"
        category_display = (filing.impact_category or "general").replace("_", " ").title()
        headline = f"{filing.form_type or 'SEC Filing'}: {category_display}"
        markers.append(
            ChartMarker(
                date=filing.filing_date,
                impact_level=filing.impact_level or "high",
                impact_category=filing.impact_category,
                headline=headline,
                reason=filing.impact_reason,
                expected_price_move=filing.expected_price_move,
                source_url=filing.filing_url,
                source_name="SEC EDGAR",
                article_id=-filing.id,   # negative to avoid collision with news IDs
                affected_tickers=list(filing.affected_preferred_tickers or []),
                source_type="sec_filing",
                form_type=filing.form_type,
            )
        )

    # ── Merge and sort by date ascending ─────────────────────────────────────
    markers.sort(key=lambda m: m.date)

    return ChartMarkersResponse(markers=markers)


# ---------------------------------------------------------------------------
# GET /api/news/{id}  — public detail page endpoint
# ---------------------------------------------------------------------------

@router.get("/{article_id}", response_model=NewsDetailResponse)
async def get_news_article(
    article_id: int,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> NewsDetailResponse:
    """
    Public endpoint — no auth required.

    Returns the full detail for a single news article including AI-generated
    summary, trader action, and price impact fields. Returns 404 if the
    article does not exist or has not been impact-classified yet
    (impact_level is null).
    """
    response.headers["Cache-Control"] = "max-age=300, stale-while-revalidate=60"

    stmt = select(NewsArticle).where(NewsArticle.id == article_id)
    article: NewsArticle | None = (await db.execute(stmt)).scalar_one_or_none()

    if article is None or article.impact_level is None:
        raise HTTPException(status_code=404, detail="Article not found")

    tagged = list(article.tagged_symbols or [])
    related_map = await _fetch_related(tagged, db)

    seen: set[str] = set()
    related: list[RelatedSecurity] = []
    for sym in tagged:
        key = sym.strip().upper() if sym else ""
        if not key:
            continue
        for sec in related_map.get(key, []):
            if sec.symbol not in seen:
                seen.add(sec.symbol)
                related.append(sec)

    pub = article.published_at.isoformat() if article.published_at else None

    return NewsDetailResponse(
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
        ai_summary=article.ai_summary,
        trader_action=article.trader_action,
        common_price_impact=article.common_price_impact,
        preferred_price_impact=article.preferred_price_impact,
        article_content=article.article_content,
        classified_by=article.classified_by,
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
    impact: str | None = Query(
        None,
        description="Filter by impact level(s). Comma-separated: 'high', 'medium', 'low', 'high,medium'.",
    ),
    market_moving: bool = Query(
        False,
        description="Shortcut for impact=high,medium. Returns only market-moving articles.",
    ),
    db: AsyncSession = Depends(get_db),
    _user=Depends(require_tier("pro")),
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
