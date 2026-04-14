"""
Historical backtest for Phase 2 stocksorters.

Purpose: Run behavioral and event-driven sorter detection logic day-by-day
against the last N days of price_history data and report:
  - Match counts per sorter per day
  - Which securities were flagged and why
  - Signal distribution and confidence breakdown

Usage:
  cd backend
  python scripts/backtest_sorters.py [--days 60] [--sorter active_buying] [--symbol ABCPRA]

This script replays the sorter logic against historical snapshots stored in
price_history, not against the live prices table. For each historical date,
it constructs a synthetic "prices" view from price_history OHLCV data and
runs the sorter detection logic.

Note:
  - bid/ask spread signals are skipped for historical dates (no historical bid/ask)
    unless price_history.bid/ask was populated going forward from the migration date.
  - News and SEC filing signals use the real timestamps in the DB, so the 24h/48h
    windows are calibrated against the actual published_at date of each article.
  - The backtest is READ-ONLY — it does not write to sorter_results.

Output:
  A text summary to stdout, plus optional CSV export via --output flag.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

sys.path.insert(0, ".")  # run from backend/ directory

from sqlalchemy import select, text

from database import job_session_maker
from models.news_article import NewsArticle
from models.price_history import PriceHistory
from models.sec_filing_classification import SecFilingClassification
from models.security import Security


# ---------------------------------------------------------------------------
# Pure threshold constants (mirrored from behavioral.py / event_driven.py)
# Keep in sync with backend/services/sorters/behavioral.py
# ---------------------------------------------------------------------------

MIN_AVG_VOLUME = 500
BREAKOUT_STRONG_PCT = 0.20             # min move % above/below prev-close to count as directional
POSITIVE_CHANGE_PCT_MIN = 0.05        # buying: change_pct >= +0.05% → positive_change_pct signal
NEGATIVE_CHANGE_PCT_MIN = 0.05        # selling: change_pct <= -0.05% → negative_change_pct signal
MIN_Z_SCORE_BUYING  = 1.5             # active_buying gate: move must be ≥ 1.5σ above normal
MIN_Z_SCORE_SELLING = 1.5             # active_selling gate: move must be ≤ −1.5σ below normal
MIN_VOL_RATIO_BUYING_SELLING = 0.7   # volume must be ≥ 70% of avg_volume_10d
VOLUME_RATIO_THRESHOLD = 1.5          # volume / avg_volume_10d threshold (was 3.0)
SPREAD_NARROWING_FACTOR = 0.80
SPREAD_WIDENING_FACTOR = 1.20
RANGE_CHOP_MAX_BAND_PCT = 0.0075      # ≤ 0.75% 3-day close band → range-bound (was 0.02)
RANGE_CHOP_MAX_VOLUME_RATIO = 1.2     # range_chop requires low volume (≤ 1.2× avg)
RANGE_CHOP_MIN_DAYS = 3               # min days of history needed for range_chop
ABNORMAL_STDDEV_MULTIPLIER = 2.5
ABNORMAL_MIN_STDDEV_DAYS = 10
ABNORMAL_52W_TOLERANCE = 0.0005
ABNORMAL_52W_MIN_CHANGE_PCT = 0.05    # must move on the day of a 52w break
HIGH_52W_SANITY_UPPER = 1.02          # reject stale yearHigh
LOW_52W_SANITY_LOWER = 0.98           # reject stale yearLow
UNUSUAL_VOL_RATIO = 3.0
NEWS_WINDOW_HOURS = 24
NO_NEWS_WINDOW_HOURS = 48
SEC_PRICE_MOVE_THRESHOLD_PCT = 1.0
SEC_FILING_WINDOW_DAYS = 1

import math


# ---------------------------------------------------------------------------
# Inline math helpers (duplicate from technical_metrics.py for script isolation)
# ---------------------------------------------------------------------------

def _sma(closes: list[float], period: int) -> float | None:
    if len(closes) < period:
        return None
    return sum(closes[-period:]) / period


def _rsi(closes: list[float], period: int = 14) -> float | None:
    if len(closes) < period + 1:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0
    return 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))


def _stddev(values: list[float]) -> float | None:
    n = len(values)
    if n < 2:
        return None
    mean = sum(values) / n
    return math.sqrt(sum((v - mean) ** 2 for v in values) / n)


def _daily_returns(closes: list[float]) -> list[float]:
    return [(closes[i] / closes[i - 1] - 1.0) * 100.0
            for i in range(1, len(closes)) if closes[i - 1] > 0]


# ---------------------------------------------------------------------------
# Backtest engine
# ---------------------------------------------------------------------------


class BacktestResult:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def add(
        self,
        eval_date: date,
        sorter_id: str,
        security_id: int,
        symbol: str,
        confidence: str,
        metadata: dict,
    ) -> None:
        self.rows.append({
            "date": eval_date.isoformat(),
            "sorter_id": sorter_id,
            "security_id": security_id,
            "symbol": symbol,
            "confidence": confidence,
            **metadata,
        })

    def summary(self) -> dict[str, dict[str, int]]:
        """Returns {sorter_id: {date: count}} nested dict."""
        counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for row in self.rows:
            counts[row["sorter_id"]][row["date"]] += 1
        return {k: dict(v) for k, v in counts.items()}

    def print_report(self) -> None:
        if not self.rows:
            print("\nNo signals detected in the backtest window.\n")
            return

        summary = self.summary()
        print("\n" + "=" * 72)
        print("STOCKSORTERS HISTORICAL BACKTEST REPORT")
        print("=" * 72)

        for sorter_id, daily_counts in sorted(summary.items()):
            dates = sorted(daily_counts)
            counts = [daily_counts[d] for d in dates]
            total = sum(counts)
            avg = total / max(len(dates), 1)
            min_c = min(counts)
            max_c = max(counts)
            print(f"\n  {sorter_id}")
            print(f"    Total matches:   {total}")
            print(f"    Days evaluated:  {len(dates)}")
            print(f"    Avg/day:         {avg:.1f}   (target: 5-30)")
            print(f"    Min/day:         {min_c}")
            print(f"    Max/day:         {max_c}")
            calibration = ""
            if avg > 100:
                calibration = "  [!] TOO NOISY -- tighten thresholds"
            elif avg < 1:
                calibration = "  [!] TOO QUIET -- loosen thresholds or check data"
            elif avg <= 5:
                calibration = "  [ok] Low (acceptable for high-quality signal)"
            elif avg <= 30:
                calibration = "  [ok] Good range"
            else:
                calibration = "  [!] Above target range (consider tightening)"
            print(f"    Calibration:    {calibration}")

            # Show confidence breakdown
            conf_counts: dict[str, int] = defaultdict(int)
            for row in self.rows:
                if row["sorter_id"] == sorter_id:
                    conf_counts[row["confidence"]] += 1
            conf_str = ", ".join(f"{k}={v}" for k, v in sorted(conf_counts.items()))
            print(f"    Confidence:      {conf_str}")

        print("\n" + "=" * 72)

        # Top 10 most-flagged securities
        sym_counts: dict[str, int] = defaultdict(int)
        for row in self.rows:
            sym_counts[row["symbol"]] += 1
        top_syms = sorted(sym_counts.items(), key=lambda x: -x[1])[:10]
        if top_syms:
            print("\nTop 10 Most-Flagged Securities:")
            for sym, cnt in top_syms:
                print(f"  {sym:<12} {cnt} matches")

        print()

    def export_csv(self, path: str) -> None:
        if not self.rows:
            return
        keys = list(self.rows[0].keys())
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
            w.writeheader()
            w.writerows(self.rows)
        print(f"Exported {len(self.rows)} rows to {path}")


# ---------------------------------------------------------------------------
# Per-day evaluation
# ---------------------------------------------------------------------------


def _z_score(change_pct: float, history: list[float], min_days: int = 10) -> float | None:
    """Z-score of today's change relative to the stock's 20-day return distribution."""
    if len(history) < min_days + 1:
        return None
    returns = _daily_returns(history[-21:])
    if len(returns) < min_days:
        return None
    mean_r = sum(returns) / len(returns)
    variance = sum((r - mean_r) ** 2 for r in returns) / len(returns)
    stddev_r = math.sqrt(variance)
    if stddev_r <= 0:
        return None
    return (change_pct - mean_r) / stddev_r


def _eval_active_buying(
    day: date,
    sym_data: dict[str, Any],
    history: list[float],  # closes oldest-first up to AND including `day`
    avg_volume_10d: float | None,
    today_volume: int | None,
    avg_spread_5d: float | None,
) -> tuple[str | None, list[str], float | None]:
    """Returns (confidence | None, signals, z_score)."""
    if avg_volume_10d is None or avg_volume_10d < MIN_AVG_VOLUME:
        return None, [], None
    if not history or len(history) < 2:
        return None, [], None
    change_pct = (history[-1] / history[-2] - 1.0) * 100.0
    if change_pct <= 0:
        return None, [], None

    # Primary gate: price moved up at all (close > prev close)
    signals = ["above_yesterday_high"]

    # Restored signal: change_pct is always reliable
    if change_pct >= POSITIVE_CHANGE_PCT_MIN:
        signals.append("positive_change_pct")

    if change_pct >= BREAKOUT_STRONG_PCT:
        signals.append("strong_breakout")

    if today_volume is not None and avg_volume_10d > 0:
        if today_volume / avg_volume_10d > VOLUME_RATIO_THRESHOLD:
            signals.append("volume_spike")

    sma20 = _sma(history, period=20)
    if sma20 is not None and history[-1] > sma20:
        signals.append("above_sma20")

    z = _z_score(change_pct, history)
    if z is None or z < MIN_Z_SCORE_BUYING:
        return None, [], z
    # Volume participation gate
    if today_volume is None or avg_volume_10d is None or avg_volume_10d <= 0:
        return None, [], z
    if today_volume / avg_volume_10d < MIN_VOL_RATIO_BUYING_SELLING:
        return None, [], z
    return _signals_to_conf(signals), signals, z


def _eval_active_selling(
    day: date,
    history: list[float],
    avg_volume_10d: float | None,
    today_volume: int | None,
) -> tuple[str | None, list[str], float | None]:
    """Returns (confidence | None, signals, z_score)."""
    if avg_volume_10d is None or avg_volume_10d < MIN_AVG_VOLUME:
        return None, [], None
    if not history or len(history) < 2:
        return None, [], None
    change_pct = (history[-1] / history[-2] - 1.0) * 100.0
    if change_pct >= 0:
        return None, [], None

    signals = ["below_yesterday_low"]

    if change_pct <= -NEGATIVE_CHANGE_PCT_MIN:
        signals.append("negative_change_pct")

    if change_pct <= -BREAKOUT_STRONG_PCT:
        signals.append("strong_breakdown")

    if today_volume is not None and avg_volume_10d > 0:
        if today_volume / avg_volume_10d > VOLUME_RATIO_THRESHOLD:
            signals.append("volume_spike")

    sma20 = _sma(history, period=20)
    if sma20 is not None and history[-1] < sma20:
        signals.append("below_sma20")

    z = _z_score(change_pct, history)
    if z is None or z > -MIN_Z_SCORE_SELLING:
        return None, [], z
    # Volume participation gate
    if today_volume is None or avg_volume_10d is None or avg_volume_10d <= 0:
        return None, [], z
    if today_volume / avg_volume_10d < MIN_VOL_RATIO_BUYING_SELLING:
        return None, [], z
    return _signals_to_conf(signals), signals, z


def _eval_range_chop(
    day: date,
    history: list[float],
    avg_volume_10d: float | None,
    today_volume: int | None,
) -> str | None:
    if avg_volume_10d is None or avg_volume_10d < MIN_AVG_VOLUME:
        return None
    if len(history) < RANGE_CHOP_MIN_DAYS:
        return None

    last3 = history[-3:]
    low3 = min(last3)
    if low3 <= 0:
        return None
    band_pct = (max(last3) - low3) / low3
    if band_pct >= RANGE_CHOP_MAX_BAND_PCT:
        return None

    # Low-volume gate: true consolidation has below-average volume
    if today_volume is not None and avg_volume_10d > 0:
        if today_volume / avg_volume_10d > RANGE_CHOP_MAX_VOLUME_RATIO:
            return None

    if band_pct < 0.002:
        return "high"
    if band_pct < 0.005:
        return "medium"
    return "low"


def _eval_abnormal_price(
    day: date,
    history: list[float],
    high_52w: float | None,
    low_52w: float | None,
    avg_volume_10d: float | None,
) -> tuple[str | None, list[str], float | None]:
    """Returns (confidence | None, reasons, z_score)."""
    if avg_volume_10d is None or avg_volume_10d < MIN_AVG_VOLUME:
        return None, [], None
    if len(history) < 2:
        return None, [], None

    change_pct = (history[-1] / history[-2] - 1.0) * 100.0
    reasons: list[str] = []
    confidence = "medium"
    z: float | None = None

    # 52w sanity checks (mirror behavioral.py fixes)
    _52w_valid = (
        high_52w is not None and low_52w is not None
        and high_52w > 0 and low_52w > 0 and high_52w > low_52w
    )
    if _52w_valid and abs(change_pct) >= ABNORMAL_52W_MIN_CHANGE_PCT:
        if (history[-1] >= high_52w * (1.0 - ABNORMAL_52W_TOLERANCE)
                and history[-1] <= high_52w * HIGH_52W_SANITY_UPPER):
            reasons.append("52w_high_break")
            confidence = "high"
        if (history[-1] <= low_52w * (1.0 + ABNORMAL_52W_TOLERANCE)
                and history[-1] >= low_52w * LOW_52W_SANITY_LOWER):
            reasons.append("52w_low_break")
            confidence = "high"

    if len(history) >= ABNORMAL_MIN_STDDEV_DAYS + 1:
        returns = _daily_returns(history[-21:])
        if len(returns) >= ABNORMAL_MIN_STDDEV_DAYS:
            mean_r = sum(returns) / len(returns)
            variance = sum((r - mean_r) ** 2 for r in returns) / len(returns)
            stddev_r = math.sqrt(variance)
            if stddev_r > 0:
                z = (change_pct - mean_r) / stddev_r
                if abs(z) >= ABNORMAL_STDDEV_MULTIPLIER:
                    reasons.append("statistical_outlier")
                    if abs(z) >= 3.0:
                        confidence = "high"

    return (confidence if reasons else None), reasons, z


def _signals_to_conf(signals: list[str]) -> str | None:
    n = len(signals)
    if n >= 3:
        return "high"
    if n >= 2:
        return "medium"
    if n >= 1:
        return "low"
    return None


# ---------------------------------------------------------------------------
# Main async runner
# ---------------------------------------------------------------------------


async def run_backtest(
    days: int = 60,
    sorter_filter: str | None = None,
    symbol_filter: str | None = None,
    output_csv: str | None = None,
) -> BacktestResult:
    result = BacktestResult()

    async with job_session_maker() as session:
        # Load securities
        sec_stmt = select(
            Security.id,
            Security.symbol,
            Security.common_stock_symbol,
            Security.company_name,
        ).where(Security.is_active.is_(True))
        if symbol_filter:
            sec_stmt = sec_stmt.where(Security.symbol == symbol_filter.upper())
        securities = (await session.execute(sec_stmt)).all()
        sec_by_id = {row.id: row for row in securities}

        print(f"\nBacktesting {len(securities)} securities over {days} days...")

        # Load price_history for all securities
        cutoff = date.today() - timedelta(days=days + 220)  # +220 for SMA-200 lookback
        ph_stmt = (
            select(
                PriceHistory.security_id,
                PriceHistory.price_date,
                PriceHistory.close,
                PriceHistory.volume,
                PriceHistory.high,
                PriceHistory.low,
            )
            .where(
                PriceHistory.security_id.in_([r.id for r in securities]),
                PriceHistory.price_date >= cutoff,
            )
            .order_by(PriceHistory.security_id.asc(), PriceHistory.price_date.asc())
        )
        ph_rows = (await session.execute(ph_stmt)).all()

        # Organise: security_id → sorted list of (date, close, volume, high, low)
        history_by_sec: dict[int, list[tuple]] = defaultdict(list)
        for row in ph_rows:
            history_by_sec[row.security_id].append(
                (row.price_date, row.close, row.volume, row.high, row.low)
            )

        # Load high/medium news for event-driven sorters
        news_cutoff = date.today() - timedelta(days=days + 3)
        news_stmt = (
            select(
                NewsArticle.tagged_symbols,
                NewsArticle.affected_preferred_tickers,
                NewsArticle.impact_level,
                NewsArticle.headline,
                NewsArticle.published_at,
            )
            .where(
                NewsArticle.published_at >= datetime.combine(news_cutoff, datetime.min.time()).replace(tzinfo=timezone.utc),
            )
        )
        news_rows = (await session.execute(news_stmt)).all()

        # Load SEC filings
        filings_stmt = (
            select(
                SecFilingClassification.symbol,
                SecFilingClassification.filing_date,
                SecFilingClassification.impact_level,
                SecFilingClassification.form_type,
                SecFilingClassification.affected_preferred_tickers,
            )
            .where(
                SecFilingClassification.impact_level.in_(["high", "medium"]),
                SecFilingClassification.filing_date >= news_cutoff.isoformat(),
            )
        )
        filing_rows = (await session.execute(filings_stmt)).all()

        # Build evaluation date range
        today = date.today()
        eval_dates = [
            today - timedelta(days=i)
            for i in range(days - 1, -1, -1)
            if (today - timedelta(days=i)).weekday() < 5  # weekdays only
        ]

        print(f"Evaluating {len(eval_dates)} trading days: "
              f"{eval_dates[0].isoformat()} to {eval_dates[-1].isoformat()}")

        SORTERS_TO_RUN = [
            "active_buying", "active_selling", "range_chop", "abnormal_price",
            "unusual_vol_news", "unusual_vol_no_news", "sec_filing_reaction",
        ]
        if sorter_filter:
            SORTERS_TO_RUN = [s for s in SORTERS_TO_RUN if s == sorter_filter]

        for eval_date in eval_dates:
            # ---- Behavioral sorters ----
            for sec_id, sec_row in sec_by_id.items():
                full_history = history_by_sec.get(sec_id, [])
                # Get all rows up to and including eval_date
                up_to = [(d, c, v, h, l) for (d, c, v, h, l) in full_history if d <= eval_date]
                if not up_to:
                    continue

                closes = [float(c) for (_, c, _, _, _) in up_to if c is not None]
                volumes = [v for (_, _, v, _, _) in up_to if v is not None]
                today_vol = int(volumes[-1]) if volumes else None

                # Compute avg_volume_10d from last 10 days of history
                recent_vols = [v for v in volumes[-10:] if v is not None]
                avg_vol_10d = (sum(recent_vols) / len(recent_vols)) if recent_vols else None

                # Compute 52w high/low from available data
                all_highs = [float(h) for (_, _, _, h, _) in full_history if h is not None]
                all_lows = [float(l) for (_, _, _, _, l) in full_history if l is not None]
                high_52w = max(all_highs) if all_highs else None
                low_52w = min(all_lows) if all_lows else None

                change_pct_today = round((closes[-1] / closes[-2] - 1) * 100, 4) if len(closes) >= 2 else None
                vol_ratio_today = round(today_vol / avg_vol_10d, 2) if today_vol and avg_vol_10d else None

                if "active_buying" in SORTERS_TO_RUN:
                    conf, sigs, z = _eval_active_buying(eval_date, {}, closes, avg_vol_10d, today_vol, None)
                    if conf:
                        result.add(eval_date, "active_buying", sec_id, sec_row.symbol, conf, {
                            "signals": sigs,
                            "change_pct": change_pct_today,
                            "z_score": round(z, 2) if z is not None else None,
                            "vol_ratio": vol_ratio_today,
                        })

                if "active_selling" in SORTERS_TO_RUN:
                    conf, sigs, z = _eval_active_selling(eval_date, closes, avg_vol_10d, today_vol)
                    if conf:
                        result.add(eval_date, "active_selling", sec_id, sec_row.symbol, conf, {
                            "signals": sigs,
                            "change_pct": change_pct_today,
                            "z_score": round(z, 2) if z is not None else None,
                            "vol_ratio": vol_ratio_today,
                        })

                if "range_chop" in SORTERS_TO_RUN:
                    conf = _eval_range_chop(eval_date, closes, avg_vol_10d, today_vol)
                    if conf:
                        last3 = closes[-3:] if len(closes) >= 3 else closes
                        result.add(eval_date, "range_chop", sec_id, sec_row.symbol, conf, {
                            "range_pct_3d": round((max(last3) - min(last3)) / min(last3) * 100, 4) if min(last3) > 0 else None,
                            "vol_ratio": vol_ratio_today,
                        })

                if "abnormal_price" in SORTERS_TO_RUN:
                    conf, reasons, z = _eval_abnormal_price(eval_date, closes, high_52w, low_52w, avg_vol_10d)
                    if conf:
                        result.add(eval_date, "abnormal_price", sec_id, sec_row.symbol, conf, {
                            "reasons": reasons,
                            "change_pct": change_pct_today,
                            "z_score": round(z, 2) if z is not None else None,
                        })

            # ---- Event-driven sorters ----
            if "unusual_vol_news" in SORTERS_TO_RUN or "unusual_vol_no_news" in SORTERS_TO_RUN:
                # Securities with unusual volume on eval_date
                unusual_secs: list[tuple[int, str, str | None, float, int]] = []
                for sec_id, sec_row in sec_by_id.items():
                    full_history = history_by_sec.get(sec_id, [])
                    on_date = [(d, c, v, h, l) for (d, c, v, h, l) in full_history if d == eval_date]
                    if not on_date:
                        continue
                    _, _, today_vol, _, _ = on_date[0]
                    if today_vol is None:
                        continue
                    up_to = [(d, c, v, h, l) for (d, c, v, h, l) in full_history if d <= eval_date]
                    vols = [v for (_, _, v, _, _) in up_to[-10:] if v is not None]
                    if not vols or len(vols) < 3:
                        continue
                    avg_v = sum(vols) / len(vols)
                    if avg_v < MIN_AVG_VOLUME:
                        continue
                    if int(today_vol) > avg_v * UNUSUAL_VOL_RATIO:
                        unusual_secs.append((sec_id, sec_row.symbol, sec_row.common_stock_symbol, avg_v, int(today_vol)))

                if unusual_secs:
                    cutoff_24h = datetime.combine(eval_date, datetime.min.time()).replace(tzinfo=timezone.utc) - timedelta(hours=NEWS_WINDOW_HOURS)
                    cutoff_news_end = datetime.combine(eval_date, datetime.max.time()).replace(tzinfo=timezone.utc)
                    cutoff_48h = cutoff_news_end - timedelta(hours=NO_NEWS_WINDOW_HOURS)

                    # Build news set for eval_date window
                    news_for_day = [
                        nr for nr in news_rows
                        if cutoff_24h <= nr.published_at <= cutoff_news_end
                        and nr.impact_level in ("high", "medium")
                    ]
                    news_48h_syms: set[str] = set()
                    for nr in news_rows:
                        if cutoff_48h <= nr.published_at <= cutoff_news_end:
                            if nr.tagged_symbols:
                                news_48h_syms.update(s.upper() for s in nr.tagged_symbols)
                            if nr.affected_preferred_tickers:
                                news_48h_syms.update(s.upper() for s in nr.affected_preferred_tickers)

                    for sec_id, sym, common_sym, avg_v, today_vol_i in unusual_secs:
                        vol_ratio = round(today_vol_i / avg_v, 2)

                        if "unusual_vol_news" in SORTERS_TO_RUN:
                            sym_u = sym.upper()
                            common_u = common_sym.upper() if common_sym else None
                            best_article = None
                            for nr in news_for_day:
                                tagged = set()
                                if nr.tagged_symbols:
                                    tagged.update(s.upper() for s in nr.tagged_symbols)
                                if nr.affected_preferred_tickers:
                                    tagged.update(s.upper() for s in nr.affected_preferred_tickers)
                                if sym_u in tagged or (common_u and common_u in tagged):
                                    if best_article is None or (nr.impact_level == "high" and best_article.impact_level != "high"):
                                        best_article = nr
                            if best_article:
                                conf = "high" if best_article.impact_level == "high" else "medium"
                                result.add(eval_date, "unusual_vol_news", sec_id, sym, conf, {
                                    "volume_ratio": vol_ratio,
                                    "news_headline": (best_article.headline or "")[:100],
                                    "news_impact_level": best_article.impact_level,
                                })

                        if "unusual_vol_no_news" in SORTERS_TO_RUN:
                            sym_u = sym.upper()
                            common_u = common_sym.upper() if common_sym else None
                            if sym_u not in news_48h_syms and (not common_u or common_u not in news_48h_syms):
                                result.add(eval_date, "unusual_vol_no_news", sec_id, sym, "medium", {
                                    "volume_ratio": vol_ratio,
                                })

            if "sec_filing_reaction" in SORTERS_TO_RUN:
                # Securities with >1% move on eval_date
                filing_date_str = eval_date.isoformat()
                prev_date = eval_date - timedelta(days=1)

                for sec_id, sec_row in sec_by_id.items():
                    full_history = history_by_sec.get(sec_id, [])
                    closes_to_date = [float(c) for (d, c, _, _, _) in full_history if d <= eval_date and c is not None]
                    if len(closes_to_date) < 2:
                        continue
                    change_pct = (closes_to_date[-1] / closes_to_date[-2] - 1.0) * 100.0
                    if abs(change_pct) < SEC_PRICE_MOVE_THRESHOLD_PCT:
                        continue

                    sym_u = sec_row.symbol.upper()
                    common_u = sec_row.common_stock_symbol.upper() if sec_row.common_stock_symbol else None

                    matching_filing = None
                    for fr in filing_rows:
                        if fr.filing_date not in (filing_date_str, prev_date.isoformat()):
                            continue
                        fr_sym_u = fr.symbol.upper() if fr.symbol else None
                        aff = set()
                        if fr.affected_preferred_tickers:
                            aff.update(s.upper() for s in fr.affected_preferred_tickers)
                        if fr_sym_u and (fr_sym_u == sym_u or fr_sym_u == common_u):
                            matching_filing = fr
                            break
                        if sym_u in aff:
                            matching_filing = fr
                            break

                    if matching_filing:
                        conf = "high" if matching_filing.impact_level == "high" else "medium"
                        result.add(eval_date, "sec_filing_reaction", sec_id, sec_row.symbol, conf, {
                            "change_pct": round(change_pct, 4),
                            "form_type": matching_filing.form_type,
                            "filing_date": matching_filing.filing_date,
                            "impact_level": matching_filing.impact_level,
                        })

    return result


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Stocksorters historical backtest")
    p.add_argument("--days", type=int, default=60, help="Number of calendar days to backtest (default: 60)")
    p.add_argument("--sorter", type=str, default=None, help="Run only this sorter ID (e.g. active_buying)")
    p.add_argument("--symbol", type=str, default=None, help="Filter to a single security symbol")
    p.add_argument("--output", type=str, default=None, help="Export results to CSV at this path")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    result = asyncio.run(run_backtest(
        days=args.days,
        sorter_filter=args.sorter,
        symbol_filter=args.symbol,
        output_csv=args.output,
    ))
    result.print_report()
    if args.output:
        result.export_csv(args.output)
