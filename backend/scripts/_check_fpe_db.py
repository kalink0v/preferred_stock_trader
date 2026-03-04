import asyncio, sys
sys.path.insert(0, '.')

async def check():
    from database import async_session_maker
    from sqlalchemy import text
    async with async_session_maker() as session:
        result = await session.execute(text(
            "SELECT etf_symbol, snapshot_date, source, COUNT(*) as cnt "
            "FROM etf_holdings "
            "WHERE etf_symbol = 'FPE' "
            "GROUP BY etf_symbol, snapshot_date, source "
            "ORDER BY snapshot_date DESC"
        ))
        rows = result.all()
        if not rows:
            print('No FPE data in DB at all.')
        for r in rows:
            print(f'  etf={r[0]}  date={r[1]}  source={r[2]}  count={r[3]}')

asyncio.run(check())
