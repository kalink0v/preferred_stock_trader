"""
News publisher scout job.

Step 24.4: runs 3x/day (09:00, 13:00, 17:00 ET weekdays) to audit the
FMP publisher landscape. For each unique `site` value seen in the latest
news batch:

  - Upserts a row into news_publisher_discoveries (tracks first_seen,
    last_seen, cumulative article_count, and example headline).
  - Sets is_classified=True if the site is in PUBLISHER_SECTION_MAP,
    False otherwise.
  - Logs a WARNING for every unclassified site so new publishers surface
    in server logs immediately, prompting addition to the map.

The job never modifies news_articles — it is read-only with respect to
the main news data. It only writes to news_publisher_discoveries.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from database import async_session_maker
from models.news_publisher_discovery import NewsPublisherDiscovery
from models.security import Security
from services.fmp_service import FMPService, FMPServiceError
from services.news_classifier import PUBLISHER_SECTION_MAP, is_classified

logger = logging.getLogger(__name__)

# Fetch a larger batch for the scout so we get a representative sample
_SCOUT_FETCH_LIMIT = 200


@dataclass
class NewsScoutResult:
    symbols_queried: int = 0
    articles_fetched: int = 0
    sites_seen: int = 0
    sites_classified: int = 0
    sites_unclassified: int = 0
    upserted: int = 0
    errors: list[str] = field(default_factory=list)


async def _load_common_stock_symbols(*, session_maker: async_sessionmaker) -> list[str]:
    async with session_maker() as session:
        result = await session.execute(
            select(Security.common_stock_symbol)
            .where(Security.common_stock_symbol.isnot(None))
            .distinct()
            .order_by(Security.common_stock_symbol)
        )
        return [row[0] for row in result.all() if row[0]]


async def scout_news_publishers(
    *,
    session_maker: async_sessionmaker = async_session_maker,
    fmp_service: FMPService | None = None,
    fetch_limit: int = _SCOUT_FETCH_LIMIT,
) -> NewsScoutResult:
    """
    Fetch a large batch of FMP news, tally publishers, and upsert into
    news_publisher_discoveries. Log warnings for any unclassified sites.
    """
    result = NewsScoutResult()

    symbols = await _load_common_stock_symbols(session_maker=session_maker)
    if not symbols:
        logger.info("scout_news_publishers: no symbols in DB, skipping.")
        return result

    result.symbols_queried = len(symbols)
    service = fmp_service or FMPService()

    try:
        articles = service.fetch_news(symbols=symbols, limit=fetch_limit)
    except FMPServiceError as exc:
        msg = f"scout_news_publishers: FMP fetch failed: {exc}"
        logger.warning(msg)
        result.errors.append(msg)
        return result

    result.articles_fetched = len(articles)

    if not articles:
        logger.info("scout_news_publishers: FMP returned 0 articles.")
        return result

    # Tally: site → (count, example_headline)
    site_counts: Counter[str] = Counter()
    site_example: dict[str, str] = {}

    for article in articles:
        site = (article.source or "").strip().lower()
        if not site:
            continue
        site_counts[site] += 1
        if site not in site_example:
            site_example[site] = article.title

    if not site_counts:
        return result

    result.sites_seen = len(site_counts)
    now = datetime.now(tz=timezone.utc)

    # Log unclassified sites before writing to DB
    unclassified = [s for s in site_counts if not is_classified(s)]
    result.sites_unclassified = len(unclassified)
    result.sites_classified = result.sites_seen - result.sites_unclassified

    for site in sorted(unclassified):
        logger.warning(
            "scout_news_publishers: UNCLASSIFIED publisher '%s' "
            "(count=%d, example='%s') — add to PUBLISHER_SECTION_MAP to assign a section.",
            site,
            site_counts[site],
            site_example.get(site, "")[:80],
        )

    # Build upsert rows for news_publisher_discoveries
    rows = [
        {
            "site": site,
            "last_seen": now,
            "article_count": count,
            "example_headline": site_example.get(site),
            "is_classified": is_classified(site),
        }
        for site, count in site_counts.items()
    ]

    async with session_maker() as session:
        stmt = pg_insert(NewsPublisherDiscovery).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_news_publisher_discoveries_site",
            set_={
                "last_seen": stmt.excluded.last_seen,
                # Accumulate total count across scout runs
                "article_count": NewsPublisherDiscovery.article_count + stmt.excluded.article_count,
                "example_headline": stmt.excluded.example_headline,
                "is_classified": stmt.excluded.is_classified,
            },
        )
        await session.execute(stmt)
        await session.commit()
        result.upserted = len(rows)

    logger.info(
        "scout_news_publishers: fetched=%d sites=%d classified=%d unclassified=%d upserted=%d",
        result.articles_fetched,
        result.sites_seen,
        result.sites_classified,
        result.sites_unclassified,
        result.upserted,
    )
    return result
