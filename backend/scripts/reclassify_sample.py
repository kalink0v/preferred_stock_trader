"""
Read-only sample reclassification script for manual QA review.

Queries the latest 10 high/medium news articles and latest 10 high/medium
SEC filings from the database, runs them through the enhanced LLM prompts,
and prints a side-by-side comparison of old vs. new output.

Does NOT write to the database.  This output is the required manual review
gate before full rollout of the enhanced prompts.

Usage:
    cd backend
    DATABASE_URL=postgresql+asyncpg://... LLM_API_KEY=... python scripts/reclassify_sample.py

Optional env vars:
    LLM_PROVIDER    -- groq | openai | deepseek | together  (default: openai)
    LLM_MODEL       -- model override (default: provider default)
    NEWS_LIMIT      -- how many news articles to sample  (default: 10)
    SEC_LIMIT       -- how many SEC filings to sample    (default: 10)
"""

from __future__ import annotations

import asyncio
import os
import sys
import textwrap
from pathlib import Path

# ── Make sure backend/ is on sys.path so imports resolve ──────────────────────
_BACKEND = Path(__file__).resolve().parent.parent
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

# ── Auto-load backend/.env if present (same as running from backend/) ─────────
_DOTENV = _BACKEND / ".env"
if _DOTENV.exists():
    with open(_DOTENV) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _key, _, _val = _line.partition("=")
                os.environ.setdefault(_key.strip(), _val.strip())

# ── Validate required env vars before touching the DB ─────────────────────────
_DATABASE_URL = os.environ.get("DATABASE_URL", "")
_LLM_API_KEY = os.environ.get("LLM_API_KEY", "")

if not _DATABASE_URL:
    print("ERROR: DATABASE_URL env var is required.", file=sys.stderr)
    sys.exit(1)
if not _LLM_API_KEY:
    print("ERROR: LLM_API_KEY env var is required.", file=sys.stderr)
    sys.exit(1)

# ── Imports (after path setup) ─────────────────────────────────────────────────
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from models.news_article import NewsArticle
from models.sec_filing_classification import SecFilingClassification
from services.llm_classifier import classify_article, classify_sec_filing
from services.article_fetcher import fetch_article_content
from services.sec_filing_classifier import _fetch_filing_text  # reuse existing fetcher
from services.security_market_context import (
    get_market_context_for_symbols,
    get_market_context_for_single_symbol,
)

_NEWS_LIMIT = int(os.environ.get("NEWS_LIMIT", "10"))
_SEC_LIMIT = int(os.environ.get("SEC_LIMIT", "10"))

# Separator width
_W = 90


def _divider(char: str = "-") -> str:
    return char * _W


def _wrap(text: str, indent: int = 6) -> str:
    """Wrap long text for terminal display."""
    prefix = " " * indent
    return textwrap.fill(text or "(none)", width=_W, initial_indent=prefix, subsequent_indent=prefix)


def _print_news_result(article: NewsArticle, new_result, market_ctx: str | None = None) -> None:
    ticker_hint = (
        article.affected_preferred_tickers[0]
        if article.affected_preferred_tickers
        else (article.source_name or "")
    )
    print(_divider("="))
    print(f"[NEWS #{article.id}] {ticker_hint}: {article.headline[:80]}")
    print(_divider())

    if market_ctx:
        print("  MARKET DATA injected into prompt:")
        for line in market_ctx.splitlines()[:6]:  # show first 6 lines (securities + header)
            print(f"    {line}")
        print()

    print("  OLD impact_level  :", article.impact_level or "(unclassified)")
    print("  OLD impact_reason :")
    print(_wrap(article.impact_reason or "(none)"))
    print()

    print("  NEW impact_level  :", new_result.impact_level)
    print("  NEW impact_category:", new_result.impact_category)
    print("  NEW trader_action  :", new_result.trader_action or "(none)")
    print("  NEW expected_move  :", new_result.expected_price_move)
    print("  NEW common_impact  :")
    print(_wrap(new_result.common_price_impact))
    print("  NEW preferred_impact:")
    print(_wrap(new_result.preferred_price_impact))
    print("  NEW ai_summary     :")
    print(_wrap(new_result.ai_summary))
    print()


def _print_sec_result(filing: SecFilingClassification, new_result, market_ctx: str | None = None) -> None:
    print(_divider("="))
    print(f"[SEC #{filing.id}] {filing.symbol} {filing.form_type} {filing.filing_date or ''}")
    print(f"  URL: {filing.filing_url[:80]}")
    print(_divider())

    if market_ctx:
        print("  MARKET DATA injected into prompt:")
        for line in market_ctx.splitlines()[:6]:
            print(f"    {line}")
        print()

    print("  OLD impact_level  :", filing.impact_level or "(unclassified)")
    print("  OLD impact_reason :")
    print(_wrap(filing.impact_reason or "(none)"))
    print()

    print("  NEW impact_level  :", new_result.impact_level)
    print("  NEW impact_category:", new_result.impact_category)
    print("  NEW trader_action  :", new_result.trader_action or "(none)")
    print("  NEW expected_move  :", new_result.expected_price_move)
    print("  NEW common_impact  :")
    print(_wrap(new_result.common_price_impact))
    print("  NEW preferred_impact:")
    print(_wrap(new_result.preferred_price_impact))
    print("  NEW ai_summary     :")
    print(_wrap(new_result.ai_summary))
    print()


async def run() -> None:
    # Build a minimal async engine from DATABASE_URL
    engine = create_async_engine(_DATABASE_URL, echo=False, pool_size=2, max_overflow=0)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    # ── Load news articles ─────────────────────────────────────────────────────
    async with session_maker() as session:
        news_rows = (await session.execute(
            select(NewsArticle)
            .where(NewsArticle.impact_level.in_(["high", "medium"]))
            .order_by(NewsArticle.classified_at.desc())
            .limit(_NEWS_LIMIT)
        )).scalars().all()

    # ── Load SEC filings ───────────────────────────────────────────────────────
    async with session_maker() as session:
        sec_rows = (await session.execute(
            select(SecFilingClassification)
            .where(SecFilingClassification.impact_level.in_(["high", "medium"]))
            .order_by(SecFilingClassification.classified_at.desc())
            .limit(_SEC_LIMIT)
        )).scalars().all()

    print()
    print(_divider("="))
    print(f"  RECLASSIFY SAMPLE -- {_NEWS_LIMIT} news + {_SEC_LIMIT} SEC filings")
    print(f"  READ-ONLY preview: no DB writes will occur")
    print(_divider("="))
    print()

    # -- News articles --
    if not news_rows:
        print("No high/medium news articles found in database.")
    else:
        print("=" * _W)
        print(f"  NEWS ARTICLES ({len(news_rows)} samples)")
        print("=" * _W)

    for article in news_rows:
        # Use cached article_content if available; otherwise try to fetch it live
        content = article.article_content
        if not content:
            content = await fetch_article_content(article.source_url, article.source_name)

        async with session_maker() as session:
            market_ctx = await get_market_context_for_symbols(
                article.tagged_symbols or [], session=session
            )

        try:
            new_result = await classify_article(
                headline=article.headline or "",
                summary=article.summary,
                matched_categories=article.matched_categories or [],
                article_content=content,
                market_context=market_ctx,
            )
        except Exception as exc:
            print(f"  [ERROR classifying news #{article.id}]: {exc}")
            continue

        _print_news_result(article, new_result, market_ctx)

    # ── SEC filings ────────────────────────────────────────────────────────────
    if not sec_rows:
        print("No high/medium SEC filings found in database.")
    else:
        print("=" * _W)
        print(f"  SEC FILINGS ({len(sec_rows)} samples)")
        print("=" * _W)

    for filing in sec_rows:
        # Use cached filing_content_cache if available; otherwise fetch live
        content = filing.filing_content_cache
        if not content and filing.filing_url:
            content = await _fetch_filing_text(filing.filing_url)

        async with session_maker() as session:
            market_ctx = await get_market_context_for_single_symbol(
                filing.symbol, session=session
            )

        try:
            new_result = await classify_sec_filing(
                company=filing.symbol,
                form_type=filing.form_type or "",
                filing_date=filing.filing_date or "",
                description="",
                filing_content=content,
                market_context=market_ctx,
            )
        except Exception as exc:
            print(f"  [ERROR classifying SEC #{filing.id}]: {exc}")
            continue

        _print_sec_result(filing, new_result, market_ctx)

    print(_divider("="))
    print("  DONE -- review output above, then confirm to proceed with full rollout.")
    print(_divider("="))
    print()

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
