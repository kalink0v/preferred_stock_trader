"""
One-time backfill: run keyword_prefilter on all existing news_articles
that have no keyword_score yet, and set impact_level + classified_by.

Run from backend/ folder with venv active:
    python backfill_keyword_scores.py
"""
import asyncio
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy import text

from services.keyword_prefilter import prefilter_article, LLM_THRESHOLD

engine = create_async_engine("postgresql+asyncpg://postgres:postgres@localhost:5432/pst_db")
Session = async_sessionmaker(engine)


async def backfill():
    classified_at = datetime.now(tz=timezone.utc)

    async with Session() as s:
        # Fetch all articles missing a keyword_score
        result = await s.execute(text("""
            SELECT id, headline, summary
            FROM news_articles
            WHERE keyword_score IS NULL
            ORDER BY published_at DESC
        """))
        rows = result.all()

    print(f"Found {len(rows)} articles to backfill...")

    updates = []
    passed = 0
    for row in rows:
        article_id, headline, summary = row
        kw = prefilter_article(headline or "", summary)

        if kw["keyword_score"] >= LLM_THRESHOLD:
            # Will be sent to LLM -- leave impact_level unset so classifier picks it up
            impact_level = None
            classified_by = None
            kw_classified_at = None
            passed += 1
        else:
            impact_level = "low"
            classified_by = "keyword_only"
            kw_classified_at = classified_at

        updates.append({
            "article_id": article_id,
            "keyword_score": kw["keyword_score"],
            "matched_categories": kw["matched_categories"] or None,
            "impact_level": impact_level,
            "classified_by": classified_by,
            "classified_at": kw_classified_at,
        })

    # Batch update
    async with Session() as s:
        await s.execute(text("""
            UPDATE news_articles
            SET
                keyword_score      = :keyword_score,
                matched_categories = :matched_categories,
                impact_level       = :impact_level,
                classified_by      = :classified_by,
                classified_at      = :classified_at
            WHERE id = :article_id
        """), updates)
        await s.commit()

    print(f"Done. Backfilled {len(updates)} articles.")
    print(f"  Passed threshold (score >= 3, awaiting LLM): {passed}")
    print(f"  Classified as low (keyword only):            {len(updates) - passed}")


asyncio.run(backfill())
