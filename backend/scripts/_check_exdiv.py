import asyncio, sys
sys.path.insert(0, ".")
from sqlalchemy import text
from database import job_session_maker

async def main():
    async with job_session_maker() as session:
        # Schema of dividends table
        r = await session.execute(text(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'dividends' "
            "ORDER BY ordinal_position"
        ))
        cols = r.all()
        print("dividends columns:")
        for c in cols:
            print(f"  {c[0]:<30} {c[1]}")

        # TWOpA recent dividends
        r2 = await session.execute(text(
            "SELECT d.* FROM dividends d "
            "JOIN securities s ON s.id = d.security_id "
            "WHERE s.symbol = 'TWOpA' ORDER BY 3 DESC LIMIT 6"
        ))
        col_names = list(r2.keys())
        print(f"\nTWOpA dividends (cols: {col_names}):")
        for row in r2.all():
            print(f"  {dict(zip(col_names, row))}")

        # Who has ex-div today or in last 3 days?
        r3 = await session.execute(text(
            "SELECT s.symbol, d.ex_dividend_date, d.dividend_amount, d.payment_date, "
            "       s.annual_amount, s.frequency "
            "FROM dividends d "
            "JOIN securities s ON s.id = d.security_id "
            "WHERE d.ex_dividend_date >= CURRENT_DATE - INTERVAL '3 days' "
            "  AND d.ex_dividend_date <= CURRENT_DATE "
            "ORDER BY d.ex_dividend_date DESC, s.symbol "
            "LIMIT 40"
        ))
        print("\nEx-div in last 3 days:")
        for row in r3.all():
            print(f"  {row.symbol:<12} ex:{row.ex_dividend_date}  div:${row.dividend_amount}  pay:{row.payment_date}")

asyncio.run(main())
