"""
QA backfill: re-classifies a handpicked set of news articles and SEC filings
with the enhanced LLM prompts and writes ai_summary, trader_action,
common_price_impact, preferred_price_impact back to the database.

Usage (from backend/):
    python scripts/qa_backfill.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent.parent
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

_DOTENV = _BACKEND / ".env"
if _DOTENV.exists():
    with open(_DOTENV) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _key, _, _val = _line.partition("=")
                os.environ.setdefault(_key.strip(), _val.strip())

from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from models.news_article import NewsArticle
from models.sec_filing_classification import SecFilingClassification
from services.llm_classifier import classify_article, classify_sec_filing
from services.article_fetcher import fetch_article_content
from services.sec_filing_classifier import _fetch_filing_text
from services.security_market_context import (
    get_market_context_for_symbols,
    get_market_context_for_single_symbol,
)

_DATABASE_URL = os.environ.get("DATABASE_URL", "")
if not _DATABASE_URL:
    print("ERROR: DATABASE_URL env var is required.", file=sys.stderr)
    sys.exit(1)

# ── Handpicked IDs for QA ─────────────────────────────────────────────────────
NEWS_IDS = [
    538970,  # [high][redemption_notice] First Horizon Redeems Series C Preferred
    546548,  # [high][dividend_cut]      Horizon Technology Finance HTFC
    526897,  # [high][dividend_cut]      Carlyle Secured Lending Dividend Reset
    569273,  # [medium][credit_upgrade]  Moody's Upgrades Flagstar Bank
]

SEC_IDS = [
    4288,    # [high][redemption_notice]     RC 8-K
    4726,    # [high][going_private_merger]  ASST 8-K
    4291,    # [medium][common_equity_offer] MSTR 424B5
]


async def run() -> None:
    engine = create_async_engine(_DATABASE_URL, echo=False, pool_size=2, max_overflow=0)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    # ── News articles ─────────────────────────────────────────────────────────
    print(f"\nProcessing {len(NEWS_IDS)} news articles...")
    for nid in NEWS_IDS:
        async with session_maker() as session:
            article: NewsArticle | None = (
                await session.execute(select(NewsArticle).where(NewsArticle.id == nid))
            ).scalar_one_or_none()

        if article is None:
            print(f"  [SKIP] news #{nid} — not found")
            continue

        print(f"  news #{nid} [{article.impact_level}][{article.impact_category}] {article.headline[:70]}")

        content = article.article_content
        if not content:
            content = await fetch_article_content(article.source_url, article.source_name)
            if content:
                print(f"    fetched article content ({len(content)} chars)")

        async with session_maker() as session:
            market_ctx = await get_market_context_for_symbols(
                article.tagged_symbols or [], session=session
            )

        try:
            result = await classify_article(
                headline=article.headline or "",
                summary=article.summary,
                matched_categories=article.matched_categories or [],
                article_content=content,
                market_context=market_ctx,
            )
        except Exception as exc:
            print(f"    [ERROR] LLM call failed: {exc}")
            continue

        async with session_maker() as session:
            db_article = (
                await session.execute(select(NewsArticle).where(NewsArticle.id == nid))
            ).scalar_one_or_none()
            if db_article:
                db_article.ai_summary = result.ai_summary or None
                db_article.trader_action = result.trader_action or None
                db_article.common_price_impact = result.common_price_impact or None
                db_article.preferred_price_impact = result.preferred_price_impact or None
                if result.expected_price_move:
                    db_article.expected_price_move = result.expected_price_move
                await session.commit()
                print(f"    SAVED — trader_action={result.trader_action}  move={result.expected_price_move}")
                print(f"    ai_summary: {(result.ai_summary or '')[:120]}")

    # ── SEC filings ───────────────────────────────────────────────────────────
    print(f"\nProcessing {len(SEC_IDS)} SEC filings...")
    for fid in SEC_IDS:
        async with session_maker() as session:
            filing: SecFilingClassification | None = (
                await session.execute(
                    select(SecFilingClassification).where(SecFilingClassification.id == fid)
                )
            ).scalar_one_or_none()

        if filing is None:
            print(f"  [SKIP] SEC #{fid} — not found")
            continue

        print(f"  SEC #{fid} [{filing.impact_level}][{filing.impact_category}] {filing.symbol} {filing.form_type} {filing.filing_date}")

        content = filing.filing_content_cache
        if not content and filing.filing_url:
            content = await _fetch_filing_text(filing.filing_url)
            if content:
                print(f"    fetched filing content ({len(content)} chars)")

        async with session_maker() as session:
            market_ctx = await get_market_context_for_single_symbol(
                filing.symbol, session=session
            )

        try:
            result = await classify_sec_filing(
                company=filing.symbol,
                form_type=filing.form_type or "",
                filing_date=filing.filing_date or "",
                description="",
                filing_content=content,
                market_context=market_ctx,
            )
        except Exception as exc:
            print(f"    [ERROR] LLM call failed: {exc}")
            continue

        async with session_maker() as session:
            db_filing = (
                await session.execute(
                    select(SecFilingClassification).where(SecFilingClassification.id == fid)
                )
            ).scalar_one_or_none()
            if db_filing:
                db_filing.ai_summary = result.ai_summary or None
                db_filing.trader_action = result.trader_action or None
                db_filing.common_price_impact = result.common_price_impact or None
                db_filing.preferred_price_impact = result.preferred_price_impact or None
                if result.expected_price_move:
                    db_filing.expected_price_move = result.expected_price_move
                if content and not db_filing.filing_content_cache:
                    db_filing.filing_content_cache = content
                await session.commit()
                print(f"    SAVED — trader_action={result.trader_action}  move={result.expected_price_move}")
                print(f"    ai_summary: {(result.ai_summary or '')[:120]}")

    print("\nDone. QA links:")
    for nid in NEWS_IDS:
        print(f"  /news/{nid}")
    for fid in SEC_IDS:
        print(f"  /sec/{fid}")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
