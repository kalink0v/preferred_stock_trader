"""
Threshold calibration inspector.
Shows raw data behind each behavioral sorter so you can judge whether
the thresholds make sense.

Usage:
  cd backend
  python scripts/_debug_thresholds.py
"""
import asyncio
import sys

sys.path.insert(0, ".")

from sqlalchemy import text

from database import job_session_maker


async def main():
    async with job_session_maker() as session:

        # ----------------------------------------------------------------
        # 1. ACTIVE BUYING — what does a "2x volume spike + positive move" look like?
        # ----------------------------------------------------------------
        print("\n" + "=" * 80)
        print("ACTIVE BUYING — top 25 candidates today (positive change, highest vol ratio)")
        print("=" * 80)
        print(f"{'Symbol':<12} {'Chg%':>7} {'Volume':>10} {'AvgVol10d':>10} {'VRatio':>8} {'Last':>7} {'SMA20':>7} {'RSI':>6}")
        print("-" * 80)
        stmt = text("""
            SELECT
                s.symbol,
                p.last,
                p.change_pct,
                p.volume,
                p.avg_volume_10d,
                ROUND(p.volume::numeric / NULLIF(p.avg_volume_10d, 0), 2) AS vol_ratio,
                cm.sma_20,
                cm.rsi_14
            FROM securities s
            JOIN prices p ON p.security_id = s.id
            LEFT JOIN calculated_metrics cm ON cm.security_id = s.id
            WHERE s.is_active = true
              AND p.change_pct > 0
              AND p.avg_volume_10d >= 500
              AND p.volume IS NOT NULL
              AND p.avg_volume_10d IS NOT NULL
            ORDER BY vol_ratio DESC NULLS LAST
            LIMIT 25
        """)
        rows = (await session.execute(stmt)).all()
        for r in rows:
            vr = float(r.vol_ratio) if r.vol_ratio else 0
            sma = f"{float(r.sma_20):.2f}" if r.sma_20 else "  n/a"
            rsi = f"{float(r.rsi_14):.1f}" if r.rsi_14 else "n/a"
            above = " [above SMA]" if r.sma_20 and float(r.last) > float(r.sma_20) else ""
            print(f"{r.symbol:<12} {float(r.change_pct):>7.2f}% {int(r.volume):>10,} {int(r.avg_volume_10d):>10,} {vr:>8.2f}x {float(r.last):>7.2f} {sma:>7} {rsi:>6}{above}")

        # Distribution: how many are at >2x, >3x, >4x today?
        dist_stmt = text("""
            SELECT
                COUNT(*) FILTER (WHERE p.volume / NULLIF(p.avg_volume_10d,0) >= 2) as ge2x,
                COUNT(*) FILTER (WHERE p.volume / NULLIF(p.avg_volume_10d,0) >= 3) as ge3x,
                COUNT(*) FILTER (WHERE p.volume / NULLIF(p.avg_volume_10d,0) >= 4) as ge4x,
                COUNT(*) FILTER (WHERE p.volume / NULLIF(p.avg_volume_10d,0) >= 5) as ge5x,
                COUNT(*) TOTAL_ACTIVE
            FROM securities s
            JOIN prices p ON p.security_id = s.id
            WHERE s.is_active = true
              AND p.change_pct > 0.3
              AND p.avg_volume_10d >= 500
              AND p.volume IS NOT NULL
        """)
        d = (await session.execute(dist_stmt)).one()
        print(f"\n  Positive move (>0.3%) securities with vol spike:")
        print(f"    >= 2x volume: {d.ge2x}")
        print(f"    >= 3x volume: {d.ge3x}")
        print(f"    >= 4x volume: {d.ge4x}")
        print(f"    >= 5x volume: {d.ge5x}")
        print(f"    Total:        {d.total_active}")

        # ----------------------------------------------------------------
        # 2. RANGE CHOP — show actual 5-day price ranges for some securities
        # ----------------------------------------------------------------
        print("\n" + "=" * 80)
        print("RANGE CHOP — sample of 5-day price ranges from price_history")
        print("Sorted by tightest range first")
        print("=" * 80)
        print(f"{'Symbol':<12} {'Days':>5} {'Low5d':>8} {'High5d':>8} {'Range%':>8} {'RSI':>6}")
        print("-" * 80)
        chop_stmt = text("""
            WITH recent AS (
                SELECT
                    ph.security_id,
                    MIN(ph.close) AS low5,
                    MAX(ph.close) AS high5,
                    COUNT(*) AS day_count
                FROM price_history ph
                WHERE ph.price_date >= CURRENT_DATE - INTERVAL '5 days'
                  AND ph.close IS NOT NULL
                GROUP BY ph.security_id
                HAVING COUNT(*) >= 3
            )
            SELECT
                s.symbol,
                r.day_count,
                r.low5,
                r.high5,
                ROUND((r.high5 - r.low5) / NULLIF(r.low5, 0) * 100, 4) AS range_pct,
                cm.rsi_14
            FROM recent r
            JOIN securities s ON s.id = r.security_id
            LEFT JOIN calculated_metrics cm ON cm.security_id = r.security_id
            WHERE s.is_active = true
              AND r.low5 > 0
            ORDER BY range_pct ASC NULLS LAST
            LIMIT 30
        """)
        rows2 = (await session.execute(chop_stmt)).all()
        for r in rows2:
            rsi = f"{float(r.rsi_14):.1f}" if r.rsi_14 else " n/a"
            rng = float(r.range_pct) if r.range_pct else 0
            flag = " [<0.8%]" if rng < 0.8 else (" [<2%]" if rng < 2.0 else "")
            print(f"{r.symbol:<12} {int(r.day_count):>5}  {float(r.low5):>8.2f}  {float(r.high5):>8.2f}  {rng:>8.4f}%  {rsi:>6}{flag}")

        # Distribution: how many securities have <0.5%, <1%, <2% 5-day range?
        dist2_stmt = text("""
            WITH recent AS (
                SELECT
                    ph.security_id,
                    MIN(ph.close) AS low5,
                    MAX(ph.close) AS high5
                FROM price_history ph
                WHERE ph.price_date >= CURRENT_DATE - INTERVAL '5 days'
                  AND ph.close IS NOT NULL
                GROUP BY ph.security_id
                HAVING COUNT(*) >= 3
                   AND MIN(ph.close) > 0
            )
            SELECT
                COUNT(*) FILTER (WHERE (high5-low5)/low5 < 0.005) AS lt_half_pct,
                COUNT(*) FILTER (WHERE (high5-low5)/low5 < 0.008) AS lt_0_8_pct,
                COUNT(*) FILTER (WHERE (high5-low5)/low5 < 0.01) AS lt_1_pct,
                COUNT(*) FILTER (WHERE (high5-low5)/low5 < 0.02) AS lt_2_pct,
                COUNT(*) AS total
            FROM recent
        """)
        d2 = (await session.execute(dist2_stmt)).one()
        print(f"\n  5-day range distribution (last 5 trading days):")
        print(f"    < 0.5%:  {d2.lt_half_pct} securities")
        print(f"    < 0.8%:  {d2.lt_0_8_pct} securities")
        print(f"    < 1.0%:  {d2.lt_1_pct} securities")
        print(f"    < 2.0%:  {d2.lt_2_pct} securities")
        print(f"    Total:   {d2.total} securities with >= 3 days data")

        # ----------------------------------------------------------------
        # 3. ABNORMAL PRICE — show securities near 52w high/low today
        # ----------------------------------------------------------------
        print("\n" + "=" * 80)
        print("ABNORMAL PRICE — securities near 52-week high OR low today")
        print("=" * 80)
        print(f"{'Symbol':<12} {'Last':>7} {'52w Hi':>8} {'52w Lo':>8} {'PctToHi':>9} {'PctToLo':>9} {'Chg%':>7}")
        print("-" * 80)
        h52_stmt = text("""
            SELECT
                s.symbol,
                p.last,
                p.high_52w,
                p.low_52w,
                p.change_pct,
                ROUND((p.last - p.high_52w) / NULLIF(p.high_52w, 0) * 100, 2) AS pct_from_high,
                ROUND((p.last - p.low_52w) / NULLIF(p.low_52w, 0) * 100, 2) AS pct_from_low
            FROM securities s
            JOIN prices p ON p.security_id = s.id
            WHERE s.is_active = true
              AND p.high_52w IS NOT NULL
              AND p.low_52w IS NOT NULL
              AND p.last IS NOT NULL
              AND p.change_pct IS NOT NULL
              AND (
                  p.last >= p.high_52w * 0.999   -- within 0.1% of 52w high
                  OR p.last <= p.low_52w * 1.001 -- within 0.1% of 52w low
              )
            ORDER BY ABS(p.change_pct) DESC
            LIMIT 25
        """)
        rows3 = (await session.execute(h52_stmt)).all()
        for r in rows3:
            near_hi = float(r.pct_from_high) if r.pct_from_high else 99
            near_lo = float(r.pct_from_low) if r.pct_from_low else 99
            flag = " [AT HIGH]" if near_hi >= -0.1 else (" [AT LOW]" if near_lo <= 0.1 else "")
            print(f"{r.symbol:<12} {float(r.last):>7.2f}  {float(r.high_52w):>8.2f}  {float(r.low_52w):>8.2f}  {float(r.pct_from_high):>9.2f}%  {float(r.pct_from_low):>9.2f}%  {float(r.change_pct):>7.2f}%{flag}")

        hi_count_stmt = text("""
            SELECT
                COUNT(*) FILTER (WHERE p.last >= p.high_52w * 0.9995) AS at_hi_tight,
                COUNT(*) FILTER (WHERE p.last >= p.high_52w * 0.999)  AS at_hi_loose,
                COUNT(*) FILTER (WHERE p.last <= p.low_52w * 1.0005)  AS at_lo_tight,
                COUNT(*) FILTER (WHERE p.last <= p.low_52w * 1.001)   AS at_lo_loose
            FROM securities s
            JOIN prices p ON p.security_id = s.id
            WHERE s.is_active = true AND p.high_52w IS NOT NULL AND p.last IS NOT NULL
        """)
        d3 = (await session.execute(hi_count_stmt)).one()
        print(f"\n  52w high/low proximity distribution:")
        print(f"    At 52w high (within 0.05%): {d3.at_hi_tight}  |  within 0.1%: {d3.at_hi_loose}")
        print(f"    At 52w low  (within 0.05%): {d3.at_lo_tight}  |  within 0.1%: {d3.at_lo_loose}")


asyncio.run(main())
