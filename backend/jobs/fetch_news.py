"""
News fetch and store job.

Step 24.3: fetch FMP stock news for all DB parent company symbols every
5 minutes, classify publisher_section, and upsert into news_articles.

Design notes
────────────
- Queries distinct FMP symbols per security: common_stock_symbol when set,
  else the preferred symbol (see jobs.fmp_parent_symbols).
- FMP is called in batches of _SYMBOL_BATCH_SIZE symbols to avoid long URLs
  and undocumented symbol limits; results are merged and deduped by source_url.
- Each article is classified via news_classifier.classify_publisher(site).
- Upsert: ON CONFLICT (source_url) DO UPDATE so re-fetched articles update
  mutable fields without creating duplicates.
- tagged_symbols from FMP are stored as-is (often common; may be preferred).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import case, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from database import job_session_maker
from jobs.fmp_parent_symbols import load_fmp_query_symbols
from models.news_article import NewsArticle
from services.fmp_service import FMPService, FMPServiceError
from services.keyword_prefilter import LLM_THRESHOLD, prefilter_article
from services.news_classifier import classify_publisher

logger = logging.getLogger(__name__)

# Max articles to keep per run (after merging batches and deduping by URL).
_FETCH_LIMIT = 300
# Symbols per FMP request to avoid long URLs and potential FMP symbol limits.
_SYMBOL_BATCH_SIZE = 50
# Articles to request per batch (FMP limit param per request).
_LIMIT_PER_BATCH = 80


@dataclass
class NewsFetchResult:
    symbols_queried: int = 0
    articles_fetched: int = 0
    articles_inserted: int = 0
    articles_updated: int = 0
    articles_skipped: int = 0
    errors: list[str] = field(default_factory=list)


def _chunked(symbols: list[str], size: int) -> list[list[str]]:
    """Split symbols into chunks of at most `size`."""
    return [symbols[i : i + size] for i in range(0, len(symbols), size)]


async def fetch_and_store_news(
    *,
    session_maker: async_sessionmaker = job_session_maker,
    fmp_service: FMPService | None = None,
    fetch_limit: int = _FETCH_LIMIT,
) -> NewsFetchResult:
    """
    Fetch the latest FMP stock news for all DB parent companies and upsert
    into the news_articles table. Symbols are requested in batches to avoid
    long URLs and FMP limits; results are merged and deduped by source_url.
    """
    result = NewsFetchResult()

    symbols, _ = await load_fmp_query_symbols(session_maker=session_maker)
    if not symbols:
        logger.info("fetch_news: no FMP query symbols in DB, skipping.")
        return result

    result.symbols_queried = len(symbols)
    service = fmp_service or FMPService()

    # Fetch in batches of symbols so each request has a short URL and FMP
    # is more likely to return data (some providers limit symbols per request).
    chunks = _chunked(symbols, _SYMBOL_BATCH_SIZE)
    seen_urls: set[str] = set()
    articles: list = []
    for chunk in chunks:
        try:
            batch = service.fetch_news(symbols=chunk, limit=_LIMIT_PER_BATCH)
        except FMPServiceError as exc:
            msg = f"FMP news fetch failed for chunk of {len(chunk)} symbols: {exc}"
            logger.warning(msg)
            result.errors.append(msg)
            continue
        for a in batch:
            if a.url and a.url not in seen_urls:
                seen_urls.add(a.url)
                articles.append(a)
        if len(articles) >= fetch_limit:
            break
    articles = articles[:fetch_limit]
    result.articles_fetched = len(articles)

    if not articles:
        logger.warning(
            "fetch_news: FMP returned 0 articles across %d symbol batches (total %d symbols). "
            "Check FMP_API_KEY and FMP rate/symbol limits.",
            len(chunks),
            len(symbols),
        )
        return result

    fetched_at = datetime.now(tz=timezone.utc)
    classified_at = fetched_at

    rows: list[dict] = []
    for article in articles:
        if not article.url:
            result.articles_skipped += 1
            continue
        headline = article.title or ""
        summary = article.text or None
        kw = prefilter_article(headline, summary)

        # Articles that pass keyword threshold await LLM; others are low by keyword alone.
        if kw["keyword_score"] >= LLM_THRESHOLD:
            impact_level = None        # awaiting LLM classification
            classified_by = None
        else:
            impact_level = "low"
            classified_by = "keyword_only"

        rows.append(
            {
                "headline": headline,
                "summary": summary,
                "source_name": article.source or None,
                "source_url": article.url,
                "published_at": article.published_at or fetched_at,
                "tagged_symbols": list(article.symbols) if article.symbols else None,
                "publisher_section": classify_publisher(article.source),
                "fetched_at": fetched_at,
                # Impact classification columns (keyword stage)
                "keyword_score": kw["keyword_score"],
                "matched_categories": kw["matched_categories"] or None,
                "impact_level": impact_level,
                "classified_by": classified_by,
                "classified_at": classified_at if classified_by else None,
            }
        )

    kw_total = len(rows)

    db_rows = rows

    if not rows:
        return result

    # Check which URLs already exist so we can report new vs updated,
    # and exclude already-classified articles from the LLM queue count.
    batch_urls = [row["source_url"] for row in db_rows]
    async with session_maker() as session:
        existing = await session.execute(
            select(NewsArticle.source_url).where(NewsArticle.source_url.in_(batch_urls))
        )
        existing_urls = set(existing.scalars().all())

    # Only count truly new articles (not yet in DB) as going to the LLM queue.
    kw_passed = sum(
        1 for r in rows
        if r["impact_level"] is None
        and r["keyword_score"] >= LLM_THRESHOLD
        and r["source_url"] not in existing_urls
    )
    logger.info(
        "fetch_news: keyword pre-filter: %d of %d new articles passed threshold (score >= 3) -- forwarded to LLM queue",
        kw_passed,
        kw_total,
    )

    new_count = sum(1 for row in db_rows if row["source_url"] not in existing_urls)
    result.articles_inserted = new_count
    result.articles_updated = len(db_rows) - new_count

    async with session_maker() as session:
        stmt = pg_insert(NewsArticle).values(db_rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=["source_url"],
            set_={
                "summary": stmt.excluded.summary,
                "publisher_section": stmt.excluded.publisher_section,
                "source_name": stmt.excluded.source_name,
                "tagged_symbols": stmt.excluded.tagged_symbols,
                "fetched_at": stmt.excluded.fetched_at,
                # When FMP omits a wire time we fall back to fetched_at for the insert;
                # on re-fetch those values are equal — keep the original published_at.
                # When FMP supplies a wire time, excluded.published_at != excluded.fetched_at.
                "published_at": case(
                    (
                        stmt.excluded.published_at == stmt.excluded.fetched_at,
                        NewsArticle.published_at,
                    ),
                    else_=stmt.excluded.published_at,
                ),
                # Update keyword fields unconditionally (cheap, idempotent)
                "keyword_score": stmt.excluded.keyword_score,
                "matched_categories": stmt.excluded.matched_categories,
            },
        )
        await session.execute(stmt)
        await session.commit()

    logger.info(
        "fetch_news: symbols=%d fetched=%d new=%d updated=%d skipped=%d errors=%d",
        result.symbols_queried,
        result.articles_fetched,
        result.articles_inserted,
        result.articles_updated,
        result.articles_skipped,
        len(result.errors),
    )
    return result
