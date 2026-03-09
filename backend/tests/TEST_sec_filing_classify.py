"""
Test script for SEC filing classification -- Phase 10 (39.35-39.38).

Runs classify_recent_sec_filings for a small set of tickers over the last 3 days
to verify the end-to-end pipeline without hitting Groq rate limits.

Usage:
    cd backend
    python tests/TEST_sec_filing_classify.py
"""

import asyncio
import os
import sys

# Make sure backend is on path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Load .env
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

from jobs.classify_sec_filings import classify_recent_sec_filings
from database import async_session_maker
from models.sec_filing_classification import SecFilingClassification
from sqlalchemy import select


TEST_SYMBOLS = ["ABR", "NLY", "C", "BAC"]   # common stock symbols (not preferred tickers)
LOOKBACK_DAYS = 3


async def main():
    print(f"Testing SEC filing classification for: {TEST_SYMBOLS}")
    print(f"Lookback: last {LOOKBACK_DAYS} days")
    print(f"LLM_API_KEY present: {bool(os.getenv('LLM_API_KEY', '').strip())}")
    print(f"LLM_PROVIDER: {os.getenv('LLM_PROVIDER', 'groq')}")
    print("-" * 60)

    # Override the symbol list by running a limited version of the job
    from services.fmp_service import FMPService, FMPServiceError
    from services.sec_filing_classifier import classify_filing
    from models.sec_filing_classification import SecFilingClassification
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from datetime import date, timedelta, datetime, timezone

    fmp = FMPService()
    from_date = date.today() - timedelta(days=LOOKBACK_DAYS)
    to_date = date.today()
    use_llm = bool(os.getenv("LLM_API_KEY", "").strip())

    TARGET_FORMS = ["8-K", "424B5"]

    total_fetched = 0
    total_classified = 0
    results_by_symbol = {}

    for symbol in TEST_SYMBOLS:
        symbol_results = []
        for form_type in TARGET_FORMS:
            try:
                filings = fmp.fetch_sec_filings(
                    symbol,
                    form_type=form_type,
                    from_date=from_date,
                    to_date=to_date,
                    limit=5,
                )
            except FMPServiceError as exc:
                print(f"  [{symbol}] FMP error for {form_type}: {exc}")
                continue

            if not filings:
                continue

            total_fetched += len(filings)
            print(f"\n[{symbol}] Found {len(filings)} {form_type} filings:")

            for filing in filings:
                url = filing.url or ""
                filing_date_str = filing.filing_date.isoformat() if filing.filing_date else (filing.accepted_date.date().isoformat() if filing.accepted_date else "")

                cls = await classify_filing(
                    symbol=symbol,
                    company=symbol,
                    form_type=filing.form_type or form_type,
                    filing_date=filing_date_str,
                    description="",
                    filing_url=url,
                    cik=filing.cik,
                    use_llm=use_llm,
                )

                total_classified += 1
                symbol_results.append({
                    "form_type": filing.form_type or form_type,
                    "date": filing_date_str,
                    "impact_level": cls.impact_level,
                    "impact_category": cls.impact_category,
                    "classified_by": cls.classified_by,
                    "llm_used": cls.llm_used,
                    "reason": cls.impact_reason,
                    "url": url,
                })

                print(f"  {filing.form_type} | {filing_date_str} | {cls.impact_level.upper():6} | {cls.impact_category} | by={cls.classified_by}")
                if cls.impact_level in ("high", "medium"):
                    print(f"    Reason: {cls.impact_reason}")

                # Store in DB
                if url:
                    stmt = pg_insert(SecFilingClassification).values(
                        filing_url=url,
                        symbol=symbol,
                        form_type=filing.form_type or form_type,
                        filing_date=filing_date_str or None,
                        impact_level=cls.impact_level,
                        impact_category=cls.impact_category,
                        impact_reason=cls.impact_reason,
                        affected_preferred_tickers=cls.affected_tickers or None,
                        expected_price_move=cls.expected_price_move,
                        matched_8k_items=cls.matched_8k_items or None,
                        keyword_score=cls.keyword_score,
                        matched_categories=cls.matched_categories or None,
                        classified_by=cls.classified_by,
                        classified_at=datetime.now(tz=timezone.utc),
                    ).on_conflict_do_update(
                        index_elements=["filing_url"],
                        set_={
                            "impact_level": cls.impact_level,
                            "impact_category": cls.impact_category,
                            "impact_reason": cls.impact_reason,
                            "classified_by": cls.classified_by,
                            "classified_at": datetime.now(tz=timezone.utc),
                        },
                    )
                    async with async_session_maker() as session:
                        await session.execute(stmt)
                        await session.commit()

                # Small delay to avoid Groq rate limits (only if LLM was used)
                if cls.llm_used:
                    print(f"    (LLM used, sleeping 2s for rate limit)")
                    await asyncio.sleep(2)

        results_by_symbol[symbol] = symbol_results

    print("\n" + "=" * 60)
    print(f"SUMMARY: fetched={total_fetched} classified={total_classified}")
    print()

    # Count by level
    all_results = [r for res in results_by_symbol.values() for r in res]
    high = sum(1 for r in all_results if r["impact_level"] == "high")
    medium = sum(1 for r in all_results if r["impact_level"] == "medium")
    low = sum(1 for r in all_results if r["impact_level"] == "low")
    llm_used = sum(1 for r in all_results if r["llm_used"])

    print(f"  High impact:   {high}")
    print(f"  Medium impact: {medium}")
    print(f"  Low impact:    {low}")
    print(f"  LLM calls:     {llm_used}")

    # Verify DB was populated
    async with async_session_maker() as session:
        rows = await session.execute(
            select(SecFilingClassification)
            .where(SecFilingClassification.symbol.in_(TEST_SYMBOLS))
            .order_by(SecFilingClassification.classified_at.desc())
            .limit(20)
        )
        db_rows = rows.scalars().all()

    print(f"\n  DB rows for test symbols: {len(db_rows)}")
    for row in db_rows[:8]:
        print(f"    {row.symbol} | {row.form_type} | {row.filing_date} | {row.impact_level} | {row.impact_category}")

    print("\nTest complete.")


if __name__ == "__main__":
    asyncio.run(main())
