"""Verify ex-dividend suppression works on live data."""
import asyncio, sys
sys.path.insert(0, ".")

from sqlalchemy import text
from database import job_session_maker
from services.sorters import behavioral


async def main():
    async with job_session_maker() as session:
        buying = await behavioral.evaluate_active_buying(session)
        selling = await behavioral.evaluate_active_selling(session)

        print("=== ACTIVE BUYING ===")
        for m in sorted(buying, key=lambda x: -(x.metadata.get("volume_ratio") or 0)):
            exdiv = " [EX-DIV ADJUSTED]" if m.metadata.get("ex_div_adjusted") else ""
            raw = m.metadata.get("raw_change_pct", m.metadata["change_pct"])
            adj = m.metadata["change_pct"]
            vr = m.metadata.get("volume_ratio") or 0
            sigs = m.metadata["signals"]
            div_info = f" div=${m.metadata.get('div_amount')} ex={m.metadata.get('ex_date')}" if exdiv else ""
            print(f"  {m.security_id:<5} {m.confidence:<7} raw:{raw:+.2f}% adj:{adj:+.2f}%  {vr:.1f}x  {sigs}{exdiv}{div_info}")
        print(f"  Total: {len(buying)}")

        print()
        print("=== ACTIVE SELLING ===")
        for m in sorted(selling, key=lambda x: -(x.metadata.get("volume_ratio") or 0)):
            exdiv = " [EX-DIV ADJUSTED]" if m.metadata.get("ex_div_adjusted") else ""
            raw = m.metadata.get("raw_change_pct", m.metadata["change_pct"])
            adj = m.metadata["change_pct"]
            vr = m.metadata.get("volume_ratio") or 0
            sigs = m.metadata["signals"]
            print(f"  {m.security_id:<5} {m.confidence:<7} raw:{raw:+.2f}% adj:{adj:+.2f}%  {vr:.1f}x  {sigs}{exdiv}")
        print(f"  Total: {len(selling)}")

        # Explicitly check TWO series
        r = await session.execute(text(
            "SELECT id, symbol FROM securities WHERE symbol IN ('TWOpA','TWOpB','TWOpC','TWOpD')"
        ))
        two_rows = r.all()
        two_ids = {row.id: row.symbol for row in two_rows}

        buy_two = [m for m in buying if m.security_id in two_ids]
        sell_two = [m for m in selling if m.security_id in two_ids]

        print()
        print("=== TWO SERIES EX-DIV CHECK ===")
        for sec_id, sym in sorted(two_ids.items(), key=lambda x: x[1]):
            in_buy = any(m.security_id == sec_id for m in buy_two)
            in_sell = any(m.security_id == sec_id for m in sell_two)
            buy_m = next((m for m in buy_two if m.security_id == sec_id), None)
            print(f"  {sym}: in_buying={in_buy} in_selling={in_sell}", end="")
            if buy_m:
                print(f"  [raw:{buy_m.metadata.get('raw_change_pct',0):+.2f}% adj:{buy_m.metadata['change_pct']:+.2f}%  sigs:{buy_m.metadata['signals']}]", end="")
            print()

        print()
        if sell_two:
            print(f"  PROBLEM: TWO series still appears in active_selling ({len(sell_two)} matches)")
        else:
            print("  OK: TWO series correctly suppressed from active_selling (ex-div adjustment working)")

        if buy_two:
            print(f"  BONUS: TWO series appears in active_buying ({len(buy_two)} matches) — stock held above the gap!")
        else:
            print("  TWO series: not in active_buying (price held near gap but didn't clear threshold)")

asyncio.run(main())
