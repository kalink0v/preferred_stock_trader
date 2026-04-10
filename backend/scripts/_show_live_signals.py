"""
Show today's live sorter signals with tickers, categories, and key numbers
for chart verification.
"""
import asyncio, sys
sys.path.insert(0, ".")

from sqlalchemy import text
from database import job_session_maker

async def main():
    async with job_session_maker() as session:

        # ----------------------------------------------------------------
        # 1. ABNORMAL PRICE — 52w high/low breaks + statistical outliers
        # ----------------------------------------------------------------
        print("\n" + "=" * 80)
        print("ABNORMAL PRICE (52w breaks — chart these first)")
        print("=" * 80)
        print(f"{'Ticker':<12} {'Last':>7} {'Chg%':>7} {'52w Hi':>8} {'52w Lo':>8} {'Reason'}")
        print("-" * 80)
        stmt = text("""
            SELECT
                s.symbol,
                s.company_name,
                p.last,
                p.change_pct,
                p.high_52w,
                p.low_52w,
                p.volume,
                p.avg_volume_10d,
                ROUND((p.last - p.high_52w) / NULLIF(p.high_52w,0) * 100, 2) AS pct_from_high,
                ROUND((p.last - p.low_52w)  / NULLIF(p.low_52w, 0)  * 100, 2) AS pct_from_low
            FROM securities s
            JOIN prices p ON p.security_id = s.id
            WHERE s.is_active = true
              AND p.high_52w IS NOT NULL AND p.low_52w IS NOT NULL
              AND p.last IS NOT NULL
              AND (
                p.last >= p.high_52w * 0.9995
                OR p.last <= p.low_52w * 1.0005
              )
            ORDER BY ABS(p.change_pct) DESC NULLS LAST
        """)
        rows = (await session.execute(stmt)).all()
        for r in rows:
            near_hi = float(r.pct_from_high) if r.pct_from_high else 99
            reason = "AT 52W HIGH" if near_hi >= -0.05 else "AT 52W LOW"
            print(f"{r.symbol:<12} {float(r.last):>7.2f} {float(r.change_pct):>7.2f}%  {float(r.high_52w):>8.2f}  {float(r.low_52w):>8.2f}  {reason}")
            print(f"             {r.company_name[:60]}")

        # ----------------------------------------------------------------
        # 2. ABNORMAL PRICE — statistical outliers (big movers today)
        # ----------------------------------------------------------------
        print("\n" + "=" * 80)
        print("ABNORMAL PRICE (biggest movers today — statistical outliers)")
        print("Min: |change_pct| > 1.5% AND avg_volume_10d >= 500")
        print("=" * 80)
        print(f"{'Ticker':<12} {'Last':>7} {'Chg%':>7} {'Volume':>10} {'AvgVol':>10} {'SMA20':>7} {'RSI':>6}")
        print("-" * 80)
        stmt2 = text("""
            SELECT
                s.symbol,
                s.company_name,
                p.last,
                p.change_pct,
                p.volume,
                p.avg_volume_10d,
                cm.sma_20,
                cm.rsi_14
            FROM securities s
            JOIN prices p ON p.security_id = s.id
            LEFT JOIN calculated_metrics cm ON cm.security_id = s.id
            WHERE s.is_active = true
              AND ABS(p.change_pct) >= 1.5
              AND p.avg_volume_10d >= 500
            ORDER BY ABS(p.change_pct) DESC
            LIMIT 30
        """)
        rows2 = (await session.execute(stmt2)).all()
        for r in rows2:
            sma = f"{float(r.sma_20):.2f}" if r.sma_20 else "  n/a"
            rsi = f"{float(r.rsi_14):.1f}" if r.rsi_14 else " n/a"
            direction = "UP " if float(r.change_pct) > 0 else "DN "
            print(f"{r.symbol:<12} {float(r.last):>7.2f} {float(r.change_pct):>+7.2f}%  {int(r.volume):>10,}  {int(r.avg_volume_10d):>10,}  {sma:>7}  {rsi:>6}  {direction}")
            print(f"             {r.company_name[:60]}")

        # ----------------------------------------------------------------
        # 3. ACTIVE BUYING — price up >= 0.5% + volume >= 3x
        # ----------------------------------------------------------------
        print("\n" + "=" * 80)
        print("ACTIVE BUYING (change >= +0.5%, volume >= 3x avg, today)")
        print("=" * 80)
        print(f"{'Ticker':<12} {'Last':>7} {'Chg%':>7} {'VRatio':>8} {'SMA20':>7} {'RSI':>6} {'Signals'}")
        print("-" * 80)
        stmt3 = text("""
            SELECT
                s.symbol,
                s.company_name,
                p.last,
                p.change_pct,
                p.volume,
                p.avg_volume_10d,
                ROUND(p.volume::numeric / NULLIF(p.avg_volume_10d,0), 2) AS vol_ratio,
                cm.sma_20,
                cm.rsi_14
            FROM securities s
            JOIN prices p ON p.security_id = s.id
            LEFT JOIN calculated_metrics cm ON cm.security_id = s.id
            WHERE s.is_active = true
              AND p.change_pct >= 0.5
              AND p.avg_volume_10d >= 500
              AND p.volume::numeric / NULLIF(p.avg_volume_10d,0) >= 3.0
            ORDER BY vol_ratio DESC NULLS LAST
        """)
        rows3 = (await session.execute(stmt3)).all()
        if not rows3:
            print("  (no matches today)")
        for r in rows3:
            sma = f"{float(r.sma_20):.2f}" if r.sma_20 else "n/a"
            rsi = f"{float(r.rsi_14):.1f}" if r.rsi_14 else "n/a"
            signals = []
            if float(r.change_pct) > 0.5: signals.append("price_up")
            if float(r.vol_ratio) >= 3.0:  signals.append(f"vol_{float(r.vol_ratio):.1f}x")
            if r.sma_20 and float(r.last) > float(r.sma_20): signals.append("above_SMA20")
            print(f"{r.symbol:<12} {float(r.last):>7.2f} {float(r.change_pct):>+7.2f}%  {float(r.vol_ratio):>8.2f}x  {sma:>7}  {rsi:>6}  {', '.join(signals)}")
            print(f"             {r.company_name[:60]}")

        # ----------------------------------------------------------------
        # 4. ACTIVE SELLING — price down >= 0.5% + volume >= 3x
        # ----------------------------------------------------------------
        print("\n" + "=" * 80)
        print("ACTIVE SELLING (change <= -0.5%, volume >= 3x avg, today)")
        print("=" * 80)
        print(f"{'Ticker':<12} {'Last':>7} {'Chg%':>7} {'VRatio':>8} {'SMA20':>7} {'RSI':>6} {'Signals'}")
        print("-" * 80)
        stmt4 = text("""
            SELECT
                s.symbol,
                s.company_name,
                p.last,
                p.change_pct,
                p.volume,
                p.avg_volume_10d,
                ROUND(p.volume::numeric / NULLIF(p.avg_volume_10d,0), 2) AS vol_ratio,
                cm.sma_20,
                cm.rsi_14
            FROM securities s
            JOIN prices p ON p.security_id = s.id
            LEFT JOIN calculated_metrics cm ON cm.security_id = s.id
            WHERE s.is_active = true
              AND p.change_pct <= -0.5
              AND p.avg_volume_10d >= 500
              AND p.volume::numeric / NULLIF(p.avg_volume_10d,0) >= 3.0
            ORDER BY vol_ratio DESC NULLS LAST
        """)
        rows4 = (await session.execute(stmt4)).all()
        if not rows4:
            print("  (no matches today)")
        for r in rows4:
            sma = f"{float(r.sma_20):.2f}" if r.sma_20 else "n/a"
            rsi = f"{float(r.rsi_14):.1f}" if r.rsi_14 else "n/a"
            signals = []
            if float(r.change_pct) < -0.5: signals.append("price_down")
            if float(r.vol_ratio) >= 3.0:  signals.append(f"vol_{float(r.vol_ratio):.1f}x")
            if r.sma_20 and float(r.last) < float(r.sma_20): signals.append("below_SMA20")
            print(f"{r.symbol:<12} {float(r.last):>7.2f} {float(r.change_pct):>+7.2f}%  {float(r.vol_ratio):>8.2f}x  {sma:>7}  {rsi:>6}  {', '.join(signals)}")
            print(f"             {r.company_name[:60]}")

        # ----------------------------------------------------------------
        # 5. UNUSUAL VOLUME + NEWS (from sorter_results if populated,
        #    else from live query against news table)
        # ----------------------------------------------------------------
        print("\n" + "=" * 80)
        print("UNUSUAL VOL + NEWS (volume >= 3x AND recent high/medium news, last 24h)")
        print("=" * 80)
        stmt5 = text("""
            SELECT
                s.symbol,
                s.company_name,
                p.last,
                p.change_pct,
                ROUND(p.volume::numeric / NULLIF(p.avg_volume_10d,0), 2) AS vol_ratio,
                na.headline,
                na.impact_level,
                na.impact_category,
                na.published_at
            FROM securities s
            JOIN prices p ON p.security_id = s.id
            JOIN news_articles na ON (
                (na.tagged_symbols @> ARRAY[s.symbol]
                 OR na.tagged_symbols @> ARRAY[s.common_stock_symbol]
                 OR na.affected_preferred_tickers @> ARRAY[s.symbol])
                AND na.published_at >= NOW() - INTERVAL '24 hours'
                AND na.impact_level IN ('high','medium')
            )
            WHERE s.is_active = true
              AND p.avg_volume_10d >= 500
              AND p.volume::numeric / NULLIF(p.avg_volume_10d,0) >= 3.0
            ORDER BY na.impact_level DESC, vol_ratio DESC
        """)
        rows5 = (await session.execute(stmt5)).all()
        if not rows5:
            print("  (no matches today — either no vol spike or no recent news)")
        for r in rows5:
            print(f"{r.symbol:<12} {float(r.last):>7.2f}  vol:{float(r.vol_ratio):.1f}x  [{r.impact_level.upper()}] {r.impact_category}")
            print(f"             {r.company_name[:50]}")
            print(f"             News: {(r.headline or '')[:70]}")

        # ----------------------------------------------------------------
        # 6. SEC FILING REACTION (from filing classifications + price moves)
        # ----------------------------------------------------------------
        print("\n" + "=" * 80)
        print("SEC FILING REACTION (>1% price move + high/medium filing, last 2 days)")
        print("=" * 80)
        stmt6 = text("""
            SELECT
                s.symbol,
                s.company_name,
                p.last,
                p.change_pct,
                f.form_type,
                f.filing_date,
                f.impact_level,
                f.impact_category,
                f.impact_reason
            FROM securities s
            JOIN prices p ON p.security_id = s.id
            JOIN sec_filing_classifications f ON (
                f.symbol = s.common_stock_symbol
                OR f.symbol = s.symbol
                OR f.affected_preferred_tickers @> ARRAY[s.symbol]
            )
            WHERE s.is_active = true
              AND ABS(p.change_pct) >= 1.0
              AND f.impact_level IN ('high','medium')
              AND f.filing_date >= (CURRENT_DATE - INTERVAL '2 days')::text
            ORDER BY f.impact_level DESC, ABS(p.change_pct) DESC
        """)
        rows6 = (await session.execute(stmt6)).all()
        if not rows6:
            print("  (no matches — no qualifying filings or price moves in last 2 days)")
        for r in rows6:
            print(f"{r.symbol:<12} {float(r.last):>7.2f}  chg:{float(r.change_pct):>+.2f}%  [{r.impact_level.upper()}] {r.form_type} filed {r.filing_date}")
            print(f"             {r.company_name[:50]}")
            print(f"             Category: {r.impact_category}")
            if r.impact_reason:
                print(f"             Reason:   {(r.impact_reason or '')[:80]}")

        # ----------------------------------------------------------------
        # 7. UNUSUAL VOL + NO NEWS (volume >= 3x, no news in 48h)
        # ----------------------------------------------------------------
        print("\n" + "=" * 80)
        print("UNUSUAL VOL + NO NEWS (volume >= 3x, no classified news in 48h)")
        print("Top 20 by volume ratio — the 'why?' signals")
        print("=" * 80)
        print(f"{'Ticker':<12} {'Last':>7} {'Chg%':>7} {'VRatio':>8} {'AvgVol':>10}  Company")
        print("-" * 80)
        stmt7 = text("""
            SELECT
                s.symbol,
                s.common_stock_symbol,
                s.company_name,
                p.last,
                p.change_pct,
                p.volume,
                p.avg_volume_10d,
                ROUND(p.volume::numeric / NULLIF(p.avg_volume_10d,0), 2) AS vol_ratio
            FROM securities s
            JOIN prices p ON p.security_id = s.id
            WHERE s.is_active = true
              AND p.avg_volume_10d >= 500
              AND p.volume::numeric / NULLIF(p.avg_volume_10d,0) >= 3.0
              AND NOT EXISTS (
                SELECT 1 FROM news_articles na
                WHERE na.published_at >= NOW() - INTERVAL '48 hours'
                  AND (
                    na.tagged_symbols @> ARRAY[s.symbol]
                    OR na.tagged_symbols @> ARRAY[s.common_stock_symbol]
                    OR na.affected_preferred_tickers @> ARRAY[s.symbol]
                  )
              )
            ORDER BY vol_ratio DESC
            LIMIT 20
        """)
        rows7 = (await session.execute(stmt7)).all()
        if not rows7:
            print("  (no matches today)")
        for r in rows7:
            chg = float(r.change_pct) if r.change_pct else 0
            print(f"{r.symbol:<12} {float(r.last):>7.2f} {chg:>+7.2f}%  {float(r.vol_ratio):>8.2f}x  {int(r.avg_volume_10d):>10,}  {r.company_name[:40]}")

asyncio.run(main())
