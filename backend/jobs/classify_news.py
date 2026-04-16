"""
LLM news classification pipeline job.

Milestone 39.11: queries news_articles where keyword_score >= 3 and
impact_level IS NULL (awaiting LLM), classifies via LLM, and stores
results back to DB.

Uses bounded concurrency (semaphore) so multiple LLM calls fly in
parallel while respecting provider rate-limits.  A single httpx client
is reused for the entire run to avoid per-call TCP/TLS overhead.

Ticker validation: LLM-suggested tickers are checked against the
securities table; any not found are silently discarded.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from config import settings
from database import job_session_maker
from jobs.post_discord_alerts import schedule_discord_dispatch
from jobs.post_twitter_alerts import schedule_dispatch
from models.news_article import NewsArticle
from models.security import Security
from services.article_fetcher import fetch_article_content
from services.llm_classifier import LLMTransientError, classify_article
from services.security_market_context import get_market_context_for_symbols

logger = logging.getLogger(__name__)

_BATCH_SIZE = 10
_CONCURRENCY = 3  # max parallel LLM calls per batch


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


def _infer_hint_category(
    headline: str,
    summary: str | None,
    matched_categories: list[str],
) -> str | None:
    """
    Infer a hint_category from headline/summary text and keyword-matched categories.
    Injected into classify_article so category-specific extraction instructions fire
    even on the first LLM pass (before the LLM determines the category itself).
    """
    text = f"{headline} {summary or ''}".lower()
    cats = set(matched_categories or [])

    if "dividend_action" in cats or "tender_exchange" in cats:
        if any(w in text for w in ("redeem", "redemption", "full redemption", "notice of redemption", "called for redemption")):
            return "redemption_notice"
        if any(w in text for w in ("tender offer", "exchange offer", "dutch auction")):
            return "tender_offer_preferred"
        if any(w in text for w in ("suspend", "defer", "deferr", "omit", "arrearage")):
            return "dividend_suspension"
        if any(w in text for w in ("delist", "delisting")):
            return "preferred_delisting"
        if any(w in text for w in ("convert", "conversion", "convertible preferred")):
            return "preferred_conversion"

    if "credit_event" in cats:
        if any(w in text for w in ("bankrupt", "chapter 11", "chapter 7", "receivership")):
            return "bankruptcy_receivership"
        if any(w in text for w in ("default", "covenant breach", "missed payment")):
            return "default_triggering_event"
        if any(w in text for w in ("downgrad",)):
            return "credit_downgrade"
        if any(w in text for w in ("upgrad",)):
            return "credit_upgrade"

    if any(c in cats for c in ("merger_acquisition", "going_private")):
        return "going_private_merger"

    return None


@dataclass
class _ArticleOutcome:
    """Internal: holds the classification result (or error) for one article."""
    article_id: int
    classification: object | None = None  # LLMClassificationResult when successful
    error_msg: str | None = None
    is_transient: bool = False
    fetched_content: str | None = None  # non-None when content was fetched on-the-fly


async def _classify_one(
    article_id: int,
    headline: str,
    summary: str | None,
    matched_categories: list[str],
    article_content: str | None,
    market_context: str | None,
    source_url: str | None,
    source_name: str | None,
    *,
    sem: asyncio.Semaphore,
    http_client: httpx.AsyncClient,
) -> _ArticleOutcome:
    """
    Classify a single article with semaphore-bounded concurrency.

    If article_content is NULL (most articles — fetch_news does not populate it),
    attempts to fetch the full press-release text on-the-fly so the LLM sees
    complete article data rather than the 500-char FMP summary snippet.
    Freshly fetched content is returned in `fetched_content` so the caller can
    write it back to the DB for future re-runs.
    """
    fetched_content: str | None = None

    # Fetch article content on-the-fly when it's missing — critical for redemption
    # notices and other high-value categories where the key data (exact per-share
    # redemption price, accrued dividends, total payout) is deep in the press release.
    if not article_content and source_url:
        fetched_content = await fetch_article_content(source_url, source_name)
        if fetched_content:
            article_content = fetched_content
            logger.debug(
                "classify_news: fetched %d chars for article id=%d",
                len(fetched_content),
                article_id,
            )

    hint_category = _infer_hint_category(headline, summary, matched_categories)

    async with sem:
        try:
            classification = await classify_article(
                headline=headline or "",
                summary=summary,
                matched_categories=matched_categories or [],
                article_content=article_content,
                market_context=market_context,
                hint_category=hint_category,
                client=http_client,
            )
            return _ArticleOutcome(
                article_id=article_id,
                classification=classification,
                fetched_content=fetched_content,
            )
        except LLMTransientError as exc:
            return _ArticleOutcome(
                article_id=article_id,
                error_msg=f"Article id={article_id}: transient LLM error (will retry): {exc}",
                is_transient=True,
            )
        except Exception as exc:
            return _ArticleOutcome(
                article_id=article_id,
                error_msg=f"Article id={article_id}: {type(exc).__name__}: {exc}",
            )


async def classify_unprocessed_news(
    *,
    session_maker: async_sessionmaker = job_session_maker,
    batch_size: int = _BATCH_SIZE,
    concurrency: int = _CONCURRENCY,
) -> ClassifyNewsResult:
    """
    Classify press-release wire articles with keyword_score >= 3 and impact_level IS NULL.

    Only articles with publisher_section='press_releases' are sent to the LLM.
    SeekingAlpha, analysis, YouTube, and other third-party opinion sources are
    excluded from LLM classification — they receive keyword scoring only.

    Articles are processed in batches with bounded concurrency to stay within
    LLM rate-limits while being much faster than sequential execution.
    """
    result = ClassifyNewsResult()

    if not (settings.llm_api_key or "").strip():
        logger.info("classify_news: LLM_API_KEY not set, skipping classification.")
        result.skipped_no_llm_key = True
        return result

    valid_symbols = await _load_valid_symbols(session_maker=session_maker)

    async with session_maker() as session:
        rows = await session.execute(
            select(
                NewsArticle.id,
                NewsArticle.headline,
                NewsArticle.summary,
                NewsArticle.matched_categories,
                NewsArticle.article_content,
                NewsArticle.tagged_symbols,
                NewsArticle.source_url,
                NewsArticle.source_name,
            )
            .where(
                NewsArticle.keyword_score >= 3,
                NewsArticle.impact_level.is_(None),
                # Only classify press-release wire articles via LLM.
                # SeekingAlpha, analysis, and YouTube articles are opinion /
                # third-party content — they are keyword-flagged but must not
                # generate AI summaries based on analyst opinions.
                NewsArticle.publisher_section == "press_releases",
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
    provider = settings.llm_provider
    sem = asyncio.Semaphore(concurrency)

    async with httpx.AsyncClient(timeout=15.0) as http_client:
        for i in range(0, len(articles), batch_size):
            batch = articles[i : i + batch_size]

            # Build market context per article (one DB session per batch, not per article)
            batch_market_contexts: dict[int, str | None] = {}
            async with session_maker() as session:
                for article_id, _headline, _summary, _cats, _content, tagged_symbols, _surl, _sname in batch:
                    ctx = await get_market_context_for_symbols(
                        tagged_symbols or [], session=session
                    )
                    batch_market_contexts[article_id] = ctx

            # Fire LLM calls concurrently (bounded by semaphore).
            # Article content is fetched on-the-fly here when missing — the
            # fetch is intentionally outside the semaphore so wire fetches
            # and LLM calls don't block each other.
            outcomes: list[_ArticleOutcome] = await asyncio.gather(*(
                _classify_one(
                    article_id, headline, summary, matched_categories or [],
                    article_content,
                    batch_market_contexts.get(article_id),
                    source_url,
                    source_name,
                    sem=sem,
                    http_client=http_client,
                )
                for article_id, headline, summary, matched_categories, article_content, _tagged, source_url, source_name in batch
            ))

            # Batch-write successful classifications in a single session
            db_updates: list[dict] = []
            for outcome in outcomes:
                if outcome.error_msg:
                    result.errors += 1
                    result.error_messages.append(outcome.error_msg)
                    if outcome.is_transient:
                        logger.warning("classify_news: %s", outcome.error_msg)
                    else:
                        logger.error("classify_news: %s", outcome.error_msg)
                    continue

                cls = outcome.classification
                validated_tickers = [
                    t for t in (cls.affected_tickers or [])
                    if t.upper() in valid_symbols
                ]

                db_updates.append({
                    "aid": outcome.article_id,
                    "impact_level": cls.impact_level,
                    "impact_category": cls.impact_category,
                    "impact_reason": cls.reason,
                    "affected_preferred_tickers": validated_tickers or None,
                    "expected_price_move": cls.expected_price_move,
                    "ai_summary": cls.ai_summary or None,
                    "trader_action": cls.trader_action or None,
                    "common_price_impact": cls.common_price_impact or None,
                    "preferred_price_impact": cls.preferred_price_impact or None,
                    "classified_at": now,
                    "classified_by": f"llm_{provider}",
                    # Persist freshly-fetched content so future re-runs don't re-fetch
                    "article_content": outcome.fetched_content,
                })

                result.articles_processed += 1
                total_latency += cls.latency_ms
                result.total_tokens_used += cls.tokens_used or 0

                if cls.impact_level == "high":
                    result.high += 1
                elif cls.impact_level == "medium":
                    result.medium += 1
                else:
                    result.low += 1

                logger.debug(
                    "classify_news: id=%d level=%s category=%s latency=%dms tickers=%s",
                    outcome.article_id,
                    cls.impact_level,
                    cls.impact_category,
                    cls.latency_ms,
                    validated_tickers,
                )

            if db_updates:
                async with session_maker() as session:
                    for row in db_updates:
                        values: dict = {
                            "impact_level": row["impact_level"],
                            "impact_category": row["impact_category"],
                            "impact_reason": row["impact_reason"],
                            "affected_preferred_tickers": row["affected_preferred_tickers"],
                            "expected_price_move": row["expected_price_move"],
                            "ai_summary": row["ai_summary"],
                            "trader_action": row["trader_action"],
                            "common_price_impact": row["common_price_impact"],
                            "preferred_price_impact": row["preferred_price_impact"],
                            "classified_at": row["classified_at"],
                            "classified_by": row["classified_by"],
                        }
                        if row["article_content"]:
                            values["article_content"] = row["article_content"]
                        await session.execute(
                            update(NewsArticle)
                            .where(NewsArticle.id == row["aid"])
                            .values(**values)
                        )
                    await session.commit()

                # Fire real-time Twitter + Discord dispatch for high-impact rows
                # after commit. Both helpers are fire-and-forget; classifier
                # latency is unchanged.
                for row in db_updates:
                    if row["impact_level"] == "high":
                        schedule_dispatch("news", row["aid"])
                        schedule_discord_dispatch("news", row["aid"])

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
