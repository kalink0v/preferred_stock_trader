import asyncio
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy import text

engine = create_async_engine("postgresql+asyncpg://postgres:postgres@localhost:5432/pst_db")
Session = async_sessionmaker(engine)

async def check():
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
        print(f"\n=== SUMMARY ===")
        print(f"Total articles     : {c[0]}")
        print(f"No score yet (old) : {c[1]}")
        print(f"Passed KW threshold: {c[2]}")
        print(f"Classified low     : {c[3]}")
        print(f"Awaiting LLM       : {c[4]}")

        r = await s.execute(text("""
            SELECT headline, keyword_score, impact_level, classified_by, fetched_at
            FROM news_articles
            ORDER BY fetched_at DESC
            LIMIT 15
        """))
        rows = r.all()
        print(f"\n=== RECENT 15 (newest first) ===")
        print(f"{'Score':>5}  {'Level':>8}  {'By':>14}  {'Fetched':>20}  Headline")
        print("-" * 100)
        for row in rows:
            h = (row[0] or "")[:40]
            score = str(row[1]) if row[1] is not None else "NULL"
            level = str(row[2] or "NULL")
            by = str(row[3] or "NULL")
            fetched = str(row[4])[:19] if row[4] else "NULL"
            print(f"{score:>5}  {level:>8}  {by:>14}  {fetched:>20}  {h}")

asyncio.run(check())
