"""
Fix: set impact_level='low', classified_by='keyword_only' for all articles
where keyword_score = 0 but impact_level is still NULL (backfill missed them).

Run from backend/ with venv active:
    python fix_zero_score_nulls.py
"""
import asyncio
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy import text

engine = create_async_engine("postgresql+asyncpg://postgres:postgres@localhost:5432/pst_db")
Session = async_sessionmaker(engine)

async def fix():
    now = datetime.now(tz=timezone.utc)
    async with Session() as s:
        # Count how many need fixing
        count_result = await s.execute(text("""
            SELECT COUNT(*) FROM news_articles
            WHERE keyword_score IS NOT NULL
              AND keyword_score < 3
              AND impact_level IS NULL
        """))
        count = count_result.scalar()
        print(f"Articles to fix: {count}")

        # Fix them
        await s.execute(text("""
            UPDATE news_articles
            SET impact_level  = 'low',
                classified_by = 'keyword_only',
                classified_at = :now
            WHERE keyword_score IS NOT NULL
              AND keyword_score < 3
              AND impact_level IS NULL
        """), {"now": now})
        await s.commit()
        print("Done.")

    # Show summary after fix
    async with Session() as s:
        counts = await s.execute(text("""
            SELECT
                COUNT(*) as total,
                COUNT(*) FILTER (WHERE keyword_score IS NULL) as no_score,
                COUNT(*) FILTER (WHERE keyword_score >= 3) as passed_threshold,
                COUNT(*) FILTER (WHERE impact_level = 'low') as low,
                COUNT(*) FILTER (WHERE impact_level IS NULL AND keyword_score IS NOT NULL) as awaiting_llm
            FROM news_articles
        """))
        c = counts.one()
        print(f"\n=== SUMMARY AFTER FIX ===")
        print(f"Total articles     : {c[0]}")
        print(f"No score yet       : {c[1]}")
        print(f"Passed KW threshold: {c[2]}")
        print(f"Classified low     : {c[3]}")
        print(f"Awaiting LLM       : {c[4]}")

asyncio.run(fix())
