"""
Backfill enrichment job.

Retroactively populates ai_summary, trader_action, and expected_price_move
on existing high/medium news articles and SEC filing classifications that
were classified before the enhanced LLM summary fields were added.

Designed to be triggered once from the Admin page after Phase 1 is deployed.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from config import settings
from database import job_session_maker
from models.news_article import NewsArticle
from models.sec_filing_classification import SecFilingClassification
from services.llm_classifier import LLMTransientError, classify_article, classify_sec_filing

logger = logging.getLogger(__name__)

_INTER_CALL_DELAY = 1.0  # seconds between LLM calls to avoid rate-limit spikes


@dataclass
class EnrichSummariesResult:
    enriched: int = 0
    skipped: int = 0
    errors: int = 0
    error_messages: list[str] = field(default_factory=list)


async def enrich_news_summaries(
    limit: int = 20,
    *,
    session_maker: async_sessionmaker = job_session_maker,
) -> EnrichSummariesResult:
    """
    Re-run the LLM on the latest ``limit`` high/medium news articles that
    have ai_summary IS NULL, and write back ai_summary, trader_action, and
    expected_price_move. classified_by is updated to append '+enriched'.
    """
    result = EnrichSummariesResult()

    if not (settings.llm_api_key or "").strip():
        logger.info("enrich_news_summaries: LLM_API_KEY not set, skipping.")
        return result

    async with session_maker() as session:
        rows = await session.execute(
            select(
                NewsArticle.id,
                NewsArticle.headline,
                NewsArticle.summary,
                NewsArticle.matched_categories,
                NewsArticle.article_content,
                NewsArticle.classified_by,
            )
            .where(
                NewsArticle.impact_level.in_(["high", "medium"]),
                NewsArticle.ai_summary.is_(None),
            )
            .order_by(NewsArticle.classified_at.desc())
            .limit(limit)
        )
        articles = rows.all()

    if not articles:
        logger.info("enrich_news_summaries: no articles need enrichment.")
        return result

    logger.info("enrich_news_summaries: enriching %d articles", len(articles))

    async with httpx.AsyncClient(timeout=20.0) as client:
        for article_id, headline, summary, matched_categories, article_content, classified_by in articles:
            try:
                cls = await classify_article(
                    headline=headline or "",
                    summary=summary,
                    matched_categories=matched_categories or [],
                    article_content=article_content,
                    client=client,
                )

                if not cls.ai_summary:
                    result.skipped += 1
                    logger.debug("enrich_news_summaries: id=%d produced empty ai_summary, skipping", article_id)
                    continue

                new_classified_by = (
                    f"{classified_by}+enriched" if classified_by and "+enriched" not in classified_by
                    else classified_by or "enriched"
                )

                async with session_maker() as session:
                    await session.execute(
                        update(NewsArticle)
                        .where(NewsArticle.id == article_id)
                        .values(
                            ai_summary=cls.ai_summary,
                            trader_action=cls.trader_action or None,
                            expected_price_move=cls.expected_price_move or None,
                            classified_by=new_classified_by,
                        )
                    )
                    await session.commit()

                result.enriched += 1
                logger.debug("enrich_news_summaries: id=%d enriched ok", article_id)

            except LLMTransientError as exc:
                result.errors += 1
                msg = f"Article id={article_id}: transient LLM error: {exc}"
                result.error_messages.append(msg)
                logger.warning("enrich_news_summaries: %s", msg)
            except Exception as exc:
                result.errors += 1
                msg = f"Article id={article_id}: {type(exc).__name__}: {exc}"
                result.error_messages.append(msg)
                logger.error("enrich_news_summaries: %s", msg)

            await asyncio.sleep(_INTER_CALL_DELAY)

    logger.info(
        "enrich_news_summaries: enriched=%d skipped=%d errors=%d",
        result.enriched,
        result.skipped,
        result.errors,
    )
    return result


async def enrich_sec_summaries(
    limit: int = 20,
    *,
    session_maker: async_sessionmaker = job_session_maker,
) -> EnrichSummariesResult:
    """
    Re-run the LLM on the latest ``limit`` high/medium SEC filing classifications
    that have ai_summary IS NULL. Uses filing_content_cache when available;
    otherwise falls back to the impact_reason as the content description.
    """
    result = EnrichSummariesResult()

    if not (settings.llm_api_key or "").strip():
        logger.info("enrich_sec_summaries: LLM_API_KEY not set, skipping.")
        return result

    async with session_maker() as session:
        rows = await session.execute(
            select(
                SecFilingClassification.id,
                SecFilingClassification.symbol,
                SecFilingClassification.form_type,
                SecFilingClassification.filing_date,
                SecFilingClassification.impact_reason,
                SecFilingClassification.filing_content_cache,
            )
            .where(
                SecFilingClassification.impact_level.in_(["high", "medium"]),
                SecFilingClassification.ai_summary.is_(None),
            )
            .order_by(SecFilingClassification.classified_at.desc())
            .limit(limit)
        )
        filings = rows.all()

    if not filings:
        logger.info("enrich_sec_summaries: no filings need enrichment.")
        return result

    logger.info("enrich_sec_summaries: enriching %d filings", len(filings))

    async with httpx.AsyncClient(timeout=20.0) as client:
        for cls_id, symbol, form_type, filing_date, impact_reason, filing_content_cache in filings:
            try:
                cls = await classify_sec_filing(
                    company=symbol,
                    form_type=form_type or "8-K",
                    filing_date=filing_date or "",
                    description=impact_reason or "",
                    filing_content=filing_content_cache,
                    client=client,
                )

                if not cls.ai_summary:
                    result.skipped += 1
                    logger.debug("enrich_sec_summaries: id=%d produced empty ai_summary, skipping", cls_id)
                    continue

                async with session_maker() as session:
                    await session.execute(
                        update(SecFilingClassification)
                        .where(SecFilingClassification.id == cls_id)
                        .values(
                            ai_summary=cls.ai_summary,
                            trader_action=cls.trader_action or None,
                            expected_price_move=cls.expected_price_move or None,
                        )
                    )
                    await session.commit()

                result.enriched += 1
                logger.debug("enrich_sec_summaries: id=%d enriched ok", cls_id)

            except LLMTransientError as exc:
                result.errors += 1
                msg = f"SEC filing id={cls_id}: transient LLM error: {exc}"
                result.error_messages.append(msg)
                logger.warning("enrich_sec_summaries: %s", msg)
            except Exception as exc:
                result.errors += 1
                msg = f"SEC filing id={cls_id}: {type(exc).__name__}: {exc}"
                result.error_messages.append(msg)
                logger.error("enrich_sec_summaries: %s", msg)

            await asyncio.sleep(_INTER_CALL_DELAY)

    logger.info(
        "enrich_sec_summaries: enriched=%d skipped=%d errors=%d",
        result.enriched,
        result.skipped,
        result.errors,
    )
    return result
