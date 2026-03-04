"""Audit 7-digit CUSIPs to decide if they also need padding."""
import asyncio, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/pst_db")
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy import text

async def run():
    engine = create_async_engine(os.environ["DATABASE_URL"], echo=False)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as s:
        rows = (await s.execute(text(
            "SELECT symbol, cusip FROM securities WHERE LENGTH(cusip) = 7 ORDER BY symbol"
        ))).all()
    print(f"7-digit CUSIPs ({len(rows)} total):")
    for sym, cusip in rows:
        print(f"  {sym:<12} {cusip}")
    await engine.dispose()

asyncio.run(run())
