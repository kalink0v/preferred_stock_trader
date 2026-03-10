"""
LLM news classification pipeline job.

Milestone 39.11: queries news_articles where keyword_score >= 3 and
impact_level IS NULL (awaiting LLM), processes in batches of 10,
calls classify_article() for each, and stores results back to DB.

Ticker validation: LLM-suggested tickers are checked against the
securities table; any not found are silently discarded.
"""

from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from database import async_session_maker
from models.news_article import NewsArticle
from models.security import Security
from services.llm_classifier import LLMTransientError, classify_article

logger = logging.getLogger(__name__)

_BATCH_SIZE = 10
_INTER_CALL_DELAY = 1.0  # seconds between LLM calls (rate-limit safety)


@dataclass
class ClassifyNewsResult:
    articles_processed: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0
    errors: int = 0
    skipped_no_llm_key: bool = False
    avg_latency_ms: float = 0.0
    total_tokens_used: int = 0
    error_messages: list[str] = field(default_factory=list)


async def _load_valid_symbols(*, session_maker: async_sessionmaker) -> set[str]:
    """Return all preferred/ETD symbols from the securities table for ticker validation."""
    async with session_maker() as session:
        result = await session.execute(select(Security.symbol).where(Security.symbol.isnot(None)))
        return {row[0].upper() for row in result.all() if row[0]}


async def classify_unprocessed_news(
    *,
    session_maker: async_sessionmaker = async_session_maker,
    batch_size: int = _BATCH_SIZE,
    inter_call_delay: float = _INTER_CALL_DELAY,
) -> ClassifyNewsResult:
    """
    Classify all news_articles with keyword_score >= 3 and impact_level IS NULL.
    Processes in batches; validates tickers against securities table before storing.
    """
    result = ClassifyNewsResult()

    if not os.getenv("LLM_API_KEY", "").strip():
        logger.info("classify_news: LLM_API_KEY not set, skipping classification.")
        result.skipped_no_llm_key = True
        return result

    # Load valid ticker set once for the whole run
    valid_symbols = await _load_valid_symbols(session_maker=session_maker)

    # Fetch all unclassified high-keyword articles
    async with session_maker() as session:
        rows = await session.execute(
            select(
                NewsArticle.id,
                NewsArticle.headline,
                NewsArticle.summary,
                NewsArticle.matched_categories,
            )
            .where(
                NewsArticle.keyword_score >= 3,
                NewsArticle.impact_level.is_(None),
            )
            .order_by(NewsArticle.published_at.desc())
        )
        articles = rows.all()

    if not articles:
        logger.info("classify_news: no unclassified articles found.")
        return result

    logger.info("classify_news: found %d articles to classify", len(articles))

    total_latency = 0
    now = datetime.now(tz=timezone.utc)
    provider = os.getenv("LLM_PROVIDER", "groq")

    # Process in batches
    for i in range(0, len(articles), batch_size):
        batch = articles[i : i + batch_size]

        for article_id, headline, summary, matched_categories in batch:
            try:
                classification = await classify_article(
                    headline=headline or "",
                    summary=summary,
                    matched_categories=matched_categories or [],
                )

                # Validate tickers against securities table
                validated_tickers = [
                    t for t in (classification.affected_tickers or [])
                    if t.upper() in valid_symbols
                ]

                # Update DB
                async with session_maker() as session:
                    await session.execute(
                        update(NewsArticle)
                        .where(NewsArticle.id == article_id)
                        .values(
                            impact_level=classification.impact_level,
                            impact_category=classification.impact_category,
                            impact_reason=classification.reason,
                            affected_preferred_tickers=validated_tickers or None,
                            expected_price_move=classification.expected_price_move,
                            classified_at=now,
                            classified_by=f"llm_{provider}",
                        )
                    )
                    await session.commit()

                result.articles_processed += 1
                total_latency += classification.latency_ms
                result.total_tokens_used += classification.tokens_used or 0

                if classification.impact_level == "high":
                    result.high += 1
                elif classification.impact_level == "medium":
                    result.medium += 1
                else:
                    result.low += 1

                logger.debug(
                    "classify_news: id=%d level=%s category=%s latency=%dms tickers=%s",
                    article_id,
                    classification.impact_level,
                    classification.impact_category,
                    classification.latency_ms,
                    validated_tickers,
                )

            except LLMTransientError as exc:
                # API/network failure: leave impact_level=NULL so the scheduler
                # retries this article on its next run (every 5 min).
                result.errors += 1
                msg = f"Article id={article_id}: transient LLM error (will retry): {exc}"
                result.error_messages.append(msg)
                logger.warning("classify_news: %s", msg)

            except Exception as exc:
                result.errors += 1
                msg = f"Article id={article_id}: {type(exc).__name__}: {exc}"
                result.error_messages.append(msg)
                logger.error("classify_news: %s", msg)

            # Rate-limit safety delay between calls
            if inter_call_delay > 0:
                await asyncio.sleep(inter_call_delay)

    if result.articles_processed > 0:
        result.avg_latency_ms = total_latency / result.articles_processed

    logger.info(
        "classify_news: processed=%d high=%d medium=%d low=%d errors=%d avg_latency=%.0fms tokens=%d",
        result.articles_processed,
        result.high,
        result.medium,
        result.low,
        result.errors,
        result.avg_latency_ms,
        result.total_tokens_used,
    )
    return result
