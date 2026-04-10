"""
Behavioral sorters — price/volume pattern detection.

Phase 2 sorters:
  active_buying   — last price ABOVE yesterday's high (breakout) + confirmation signals
  active_selling  — last price BELOW yesterday's low  (breakdown) + confirmation signals
  range_chop      — last price inside 3-day intraday high-low band from price_history; band ≤2% wide;
                    engine drops buying/selling/abnormal for the same security
  abnormal_price  — price move > 2.5 stddev from 20d mean, OR 52w high/low break

Primary gate for buying/selling:
  A stock is only in "Active Buying Pressure" if today's price has broken ABOVE yesterday's
  high.  Similarly it is only in "Active Selling Pressure" if today's price has broken BELOW
  yesterday's low.  Stocks trading within yesterday's high-low range are not showing true
  directional pressure — they belong in Range / Chop.

  The further the breakout above yesterday's high (or breakdown below yesterday's low), the
  stronger the pressure signal.  breakout_pct / breakdown_pct in metadata quantifies this.

Ex-dividend adjustment:
  On ex-div day a preferred stock drops by roughly the dividend amount (e.g. -$0.50).
  We add back the dividend dollar amount to last_price before comparing to yesterday's high/low:

    adjusted_last = last_price + dividend_amount   (cash adjustment, not % adjustment)

  Rules:
    - active_buying:  compare adjusted_last to yesterday_high.
    - active_selling: compare adjusted_last to yesterday_low.
    - If ex-div adjusted price is still below yesterday_high → suppress buying match.
    - If ex-div adjusted price is still above yesterday_low → suppress selling match.
    - Window: today OR within POST_EXDIV_DAYS calendar days after ex-date.
"""

from __future__ import annotations

import logging
import math
from datetime import date, timedelta

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.calculated_metric import CalculatedMetric
from models.dividend import Dividend
from models.price import Price
from models.price_history import PriceHistory
from models.security import Security
from services.sorter_engine import SorterMatch, registry

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Thresholds — tunable constants
# ---------------------------------------------------------------------------

# Minimum average volume to avoid noise on illiquid instruments
MIN_AVG_VOLUME = 500

# active_buying / active_selling
# Primary gate: price must be above (buying) or below (selling) yesterday's high/low.
# Secondary signals then determine confidence.
BREAKOUT_STRONG_PCT = 0.50        # breakout_pct >= 0.5% above yesterday_high = "strong_breakout"
VOLUME_RATIO_THRESHOLD = 3.0      # volume / avg_volume_10d
SPREAD_NARROWING_FACTOR = 0.80    # spread < 80% of 5d avg → "narrowing"
SPREAD_WIDENING_FACTOR = 1.20     # spread > 120% of 5d avg → "widening"

# range_chop
# Stock is range-bound when today's last price sits within the 3-day intraday high-low
# band (max-high / min-low across last 3 trading days from price_history).
# The band width cap prevents classifying genuinely volatile stocks as consolidating.
RANGE_CHOP_MAX_3D_BAND_PCT = 0.02   # ≤ 2.0% 3-day high-low band → range-bound
RANGE_CHOP_MIN_OHLCV_DAYS = 2       # need at least 2 days with real intraday high > low
                                     # (1-day data fetched after market close has high==low)

# abnormal_price
ABNORMAL_STDDEV_MULTIPLIER = 2.5  # |change_pct| > mean + 2.5σ
ABNORMAL_MIN_STDDEV_DAYS = 10
ABNORMAL_52W_TOLERANCE = 0.0005   # price must be within 0.05% of 52w high/low

# Ex-dividend adjustment window
POST_EXDIV_DAYS = 3

# Sorter IDs
SORTER_FAMILY = "behavioral"
SORTER_ACTIVE_BUYING = "active_buying"
SORTER_ACTIVE_SELLING = "active_selling"
SORTER_RANGE_CHOP = "range_chop"
SORTER_ABNORMAL_PRICE = "abnormal_price"


# ---------------------------------------------------------------------------
# Data loading helpers
# ---------------------------------------------------------------------------


async def _load_behavioral_data(
    session: AsyncSession,
) -> tuple[
    list,                                                                  # price rows
    dict[int, CalculatedMetric],                                           # metrics by security_id
    dict[int, list[tuple[date, float | None, float | None, float | None]]],# history: (date,high,low,close)
    dict[int, tuple[date, float]],                                         # exdiv_by_sec
    dict[int, tuple[float, float, float]],                                 # yesterday_by_sec: (high,low,close)
]:
    """Load all data needed for behavioral sorters in a single pass."""

    # ── Live prices ──────────────────────────────────────────────────────────
    # Price.close = yesterday's close (FMP prev_close) — used as fallback reference
    # when price_history OHLCV is not yet available for a given security.
    price_stmt = (
        select(
            Security.id.label("security_id"),
            Security.symbol,
            Price.last,
            Price.close,
            Price.change_pct,
            Price.volume,
            Price.avg_volume_10d,
            Price.bid,
            Price.ask,
            Price.high_52w,
            Price.low_52w,
        )
        .join(Price, Price.security_id == Security.id)
        .where(Security.is_active.is_(True))
    )
    price_rows = (await session.execute(price_stmt)).all()

    # ── Calculated metrics ───────────────────────────────────────────────────
    metrics_stmt = select(CalculatedMetric)
    metrics_by_sec: dict[int, CalculatedMetric] = {
        cm.security_id: cm
        for cm in (await session.execute(metrics_stmt)).scalars().all()
    }

    # ── Price history (last 40 calendar days, with OHLCV for range_chop / stddev) ──
    # Includes high and low so range_chop can use actual intraday range, not just closes.
    cutoff = date.today() - timedelta(days=40)
    history_stmt = (
        select(
            PriceHistory.security_id,
            PriceHistory.price_date,
            PriceHistory.high,
            PriceHistory.low,
            PriceHistory.close,
        )
        .where(PriceHistory.price_date >= cutoff)
        .order_by(PriceHistory.security_id.asc(), PriceHistory.price_date.asc())
    )
    history_by_sec: dict[int, list[tuple[date, float | None, float | None, float | None]]] = {}
    for row in (await session.execute(history_stmt)).all():
        history_by_sec.setdefault(row.security_id, []).append((
            row.price_date,
            float(row.high) if row.high is not None else None,
            float(row.low) if row.low is not None else None,
            float(row.close) if row.close is not None else None,
        ))

    # ── Yesterday's OHLC (most recent prior-day row per security) ────────────
    # Used as the primary gate for buying/selling breakout logic.
    # Populated by fetch_prices.py writing day_high/day_low to price_history each run.
    #
    # STALENESS GUARD: reject rows older than 5 calendar days — those are from the
    # historical backfill and do not represent a meaningful "yesterday" reference.
    stale_cutoff = date.today() - timedelta(days=5)
    prev_date_subq = (
        select(
            PriceHistory.security_id,
            func.max(PriceHistory.price_date).label("prev_date"),
        )
        .where(
            PriceHistory.price_date < date.today(),
            PriceHistory.price_date >= stale_cutoff,
        )
        .group_by(PriceHistory.security_id)
        .subquery()
    )
    yesterday_stmt = (
        select(
            PriceHistory.security_id,
            PriceHistory.price_date,
            PriceHistory.high,
            PriceHistory.low,
            PriceHistory.close,
        )
        .join(
            prev_date_subq,
            and_(
                PriceHistory.security_id == prev_date_subq.c.security_id,
                PriceHistory.price_date == prev_date_subq.c.prev_date,
            ),
        )
    )
    yesterday_by_sec: dict[int, tuple[float, float, float]] = {}
    for row in (await session.execute(yesterday_stmt)).all():
        if row.high is not None and row.low is not None:
            yesterday_by_sec[row.security_id] = (
                float(row.high),
                float(row.low),
                float(row.close) if row.close is not None else float(row.high),
            )

    # ── Ex-dividend records (today + last POST_EXDIV_DAYS calendar days) ─────
    exdiv_cutoff = date.today() - timedelta(days=POST_EXDIV_DAYS)
    exdiv_stmt = (
        select(
            Dividend.security_id,
            Dividend.ex_date,
            Dividend.amount,
        )
        .where(
            Dividend.ex_date >= exdiv_cutoff,
            Dividend.ex_date <= date.today(),
            Dividend.is_suspended.is_(False),
            Dividend.amount.is_not(None),
            Dividend.amount > 0,
        )
        .order_by(Dividend.security_id.asc(), Dividend.ex_date.desc())
    )
    exdiv_by_sec: dict[int, tuple[date, float]] = {}
    for row in (await session.execute(exdiv_stmt)).all():
        if row.security_id not in exdiv_by_sec:
            exdiv_by_sec[row.security_id] = (row.ex_date, float(row.amount))

    return price_rows, metrics_by_sec, history_by_sec, exdiv_by_sec, yesterday_by_sec


# ---------------------------------------------------------------------------
# Sorter: active_buying
# ---------------------------------------------------------------------------


@registry.register
async def evaluate_active_buying(session: AsyncSession) -> list[SorterMatch]:
    """
    Active Buying Pressure.

    PRIMARY GATE: today's last price (ex-div adjusted) must be ABOVE yesterday's high.
    Stocks trading within yesterday's range are not showing true buying pressure.

    The breakout_pct measures how far above yesterday's high the price is:
      breakout_pct = (adjusted_last - yesterday_high) / yesterday_high * 100

    Confidence signals (after passing the gate):
      - strong_breakout: breakout_pct >= BREAKOUT_STRONG_PCT (≥0.5%)
      - volume_spike:    volume / avg_volume_10d > VOLUME_RATIO_THRESHOLD
      - spread_narrowing: current spread < avg_spread_5d * 0.80
      - above_sma20:     last > SMA-20

    Confidence: high if ≥3 signals (incl. primary); medium if ≥2; skip if only primary.
    """
    evaluate_active_buying._sorter_id = SORTER_ACTIVE_BUYING

    price_rows, metrics_by_sec, _, exdiv_by_sec, yesterday_by_sec = await _load_behavioral_data(session)
    matches: list[SorterMatch] = []

    for row in price_rows:
        if not _passes_liquidity_guard(row.avg_volume_10d):
            continue
        if row.last is None:
            continue

        last_f = float(row.last)

        # Ex-dividend adjustment: add back the dividend dollar amount so we compare
        # "clean" price to yesterday's range (which was pre-ex-div).
        exdiv_info = exdiv_by_sec.get(row.security_id)
        div_amount: float = 0.0
        ex_date: date | None = None
        if exdiv_info is not None:
            ex_date, div_amount = exdiv_info

        adjusted_last = last_f + div_amount

        # Resolve the reference price for the breakout gate.
        # Preferred source: yesterday's actual intraday high from price_history
        # (written daily by fetch_prices.py after the fix).
        # Fallback: yesterday's close (Price.close = FMP prev_close) when OHLCV
        # is not yet available.  Using close as reference is more conservative than
        # high (easier to exceed), so we require ≥ BREAKOUT_STRONG_PCT in fallback.
        yesterday = yesterday_by_sec.get(row.security_id)
        using_close_fallback = False
        if yesterday is not None:
            yesterday_high, yesterday_low, _ = yesterday
        elif row.close is not None:
            # Fallback: treat prev_close as the pivot; require ≥ BREAKOUT_STRONG_PCT
            # above it (same as the "strong_breakout" threshold) to avoid noise.
            yesterday_high = float(row.close)
            yesterday_low = float(row.close)
            using_close_fallback = True
        else:
            continue  # no reference price available at all → skip

        # PRIMARY GATE: must be above yesterday's high (or close in fallback mode)
        if adjusted_last <= yesterday_high:
            continue  # within or below yesterday's range — Range / Chop territory

        breakout_pct = (adjusted_last - yesterday_high) / yesterday_high * 100.0

        # In fallback mode the reference is prev_close (not a true high), so require
        # a stronger move to avoid false positives.
        if using_close_fallback and breakout_pct < BREAKOUT_STRONG_PCT:
            continue

        # ── Confidence signals ────────────────────────────────────────────────
        signals: list[str] = ["above_yesterday_high"]
        cm = metrics_by_sec.get(row.security_id)

        if breakout_pct >= BREAKOUT_STRONG_PCT:
            signals.append("strong_breakout")

        if row.volume is not None and row.avg_volume_10d is not None:
            ratio = float(row.volume) / float(row.avg_volume_10d)
            if ratio > VOLUME_RATIO_THRESHOLD:
                signals.append("volume_spike")

        if cm is not None and cm.bid_ask_spread is not None and cm.avg_bid_ask_spread_5d is not None:
            if float(cm.bid_ask_spread) < float(cm.avg_bid_ask_spread_5d) * SPREAD_NARROWING_FACTOR:
                signals.append("spread_narrowing")
        elif row.bid is not None and row.ask is not None and cm is not None and cm.avg_bid_ask_spread_5d is not None:
            mid = (float(row.bid) + float(row.ask)) / 2.0
            if mid > 0:
                current_spread = (float(row.ask) - float(row.bid)) / mid * 100.0
                if current_spread < float(cm.avg_bid_ask_spread_5d) * SPREAD_NARROWING_FACTOR:
                    signals.append("spread_narrowing")

        if cm is not None and cm.sma_20 is not None:
            if last_f > float(cm.sma_20):
                signals.append("above_sma20")

        # Need at least one confirmation beyond the primary gate
        if len(signals) < 2:
            continue

        confidence = "high" if len(signals) >= 3 else "medium"
        volume_ratio = _volume_ratio(row.volume, row.avg_volume_10d)

        meta: dict = {
            "signals": signals,
            "last": round(last_f, 4),
            "yesterday_high": round(yesterday_high, 4),
            "yesterday_low": round(yesterday_low, 4),
            "breakout_pct": round(breakout_pct, 4),
            "change_pct": round(float(row.change_pct), 4) if row.change_pct is not None else None,
            "volume_ratio": round(volume_ratio, 2) if volume_ratio else None,
            "sma_20": float(cm.sma_20) if cm and cm.sma_20 else None,
            "bid_ask_spread": float(cm.bid_ask_spread) if cm and cm.bid_ask_spread else None,
            "avg_bid_ask_spread_5d": float(cm.avg_bid_ask_spread_5d) if cm and cm.avg_bid_ask_spread_5d else None,
        }
        if using_close_fallback:
            meta["ref_source"] = "prev_close"  # no intraday OHLCV yet
        if exdiv_info is not None:
            meta["ex_div_adjusted"] = True
            meta["ex_date"] = ex_date.isoformat() if ex_date else None
            meta["div_amount"] = round(div_amount, 4)
            meta["adjusted_last"] = round(adjusted_last, 4)

        matches.append(
            SorterMatch(
                security_id=row.security_id,
                sorter_id=SORTER_ACTIVE_BUYING,
                sorter_family=SORTER_FAMILY,
                confidence=confidence,
                metadata=meta,
                expires_delta=timedelta(hours=6),
            )
        )

    logger.info("active_buying: %d matches", len(matches))
    return matches


evaluate_active_buying._sorter_id = SORTER_ACTIVE_BUYING


# ---------------------------------------------------------------------------
# Sorter: active_selling
# ---------------------------------------------------------------------------


@registry.register
async def evaluate_active_selling(session: AsyncSession) -> list[SorterMatch]:
    """
    Active Selling Pressure.

    PRIMARY GATE: today's last price (ex-div adjusted) must be BELOW yesterday's low.
    Stocks trading within yesterday's range are not showing true selling pressure.

    The breakdown_pct measures how far below yesterday's low the price has fallen:
      breakdown_pct = (yesterday_low - adjusted_last) / yesterday_low * 100

    Confidence signals (after passing the gate):
      - strong_breakdown: breakdown_pct >= BREAKOUT_STRONG_PCT (≥0.5%)
      - volume_spike:     volume / avg_volume_10d > VOLUME_RATIO_THRESHOLD
      - spread_widening:  current spread > avg_spread_5d * 1.20
      - below_sma20:      last < SMA-20

    Confidence: high if ≥3 signals; medium if ≥2; skip if only primary.
    """
    evaluate_active_selling._sorter_id = SORTER_ACTIVE_SELLING

    price_rows, metrics_by_sec, _, exdiv_by_sec, yesterday_by_sec = await _load_behavioral_data(session)
    matches: list[SorterMatch] = []

    for row in price_rows:
        if not _passes_liquidity_guard(row.avg_volume_10d):
            continue
        if row.last is None:
            continue

        last_f = float(row.last)

        # Ex-dividend adjustment: add back dividend so we compare "clean" price.
        exdiv_info = exdiv_by_sec.get(row.security_id)
        div_amount: float = 0.0
        ex_date_sell: date | None = None
        if exdiv_info is not None:
            ex_date_sell, div_amount = exdiv_info

        adjusted_last = last_f + div_amount

        # Resolve the reference price for the breakdown gate.
        yesterday = yesterday_by_sec.get(row.security_id)
        using_close_fallback = False
        if yesterday is not None:
            yesterday_high, yesterday_low, _ = yesterday
        elif row.close is not None:
            yesterday_high = float(row.close)
            yesterday_low = float(row.close)
            using_close_fallback = True
        else:
            continue

        # PRIMARY GATE: adjusted price must be BELOW yesterday's low (or close in fallback)
        if adjusted_last >= yesterday_low:
            continue  # within or above yesterday's range — not true selling pressure

        breakdown_pct = (yesterday_low - adjusted_last) / yesterday_low * 100.0

        # In fallback mode (no intraday OHLCV), require a stronger move to filter noise.
        if using_close_fallback and breakdown_pct < BREAKOUT_STRONG_PCT:
            continue

        # ── Confidence signals ────────────────────────────────────────────────
        signals: list[str] = ["below_yesterday_low"]
        cm = metrics_by_sec.get(row.security_id)

        if breakdown_pct >= BREAKOUT_STRONG_PCT:
            signals.append("strong_breakdown")

        if row.volume is not None and row.avg_volume_10d is not None:
            ratio = float(row.volume) / float(row.avg_volume_10d)
            if ratio > VOLUME_RATIO_THRESHOLD:
                signals.append("volume_spike")

        if cm is not None and cm.bid_ask_spread is not None and cm.avg_bid_ask_spread_5d is not None:
            if float(cm.bid_ask_spread) > float(cm.avg_bid_ask_spread_5d) * SPREAD_WIDENING_FACTOR:
                signals.append("spread_widening")

        if cm is not None and cm.sma_20 is not None:
            if last_f < float(cm.sma_20):
                signals.append("below_sma20")

        if len(signals) < 2:
            continue

        confidence = "high" if len(signals) >= 3 else "medium"
        volume_ratio = _volume_ratio(row.volume, row.avg_volume_10d)

        meta: dict = {
            "signals": signals,
            "last": round(last_f, 4),
            "yesterday_high": round(yesterday_high, 4),
            "yesterday_low": round(yesterday_low, 4),
            "breakdown_pct": round(breakdown_pct, 4),
            "change_pct": round(float(row.change_pct), 4) if row.change_pct is not None else None,
            "volume_ratio": round(volume_ratio, 2) if volume_ratio else None,
            "sma_20": float(cm.sma_20) if cm and cm.sma_20 else None,
            "bid_ask_spread": float(cm.bid_ask_spread) if cm and cm.bid_ask_spread else None,
            "avg_bid_ask_spread_5d": float(cm.avg_bid_ask_spread_5d) if cm and cm.avg_bid_ask_spread_5d else None,
        }
        if using_close_fallback:
            meta["ref_source"] = "prev_close"
        if exdiv_info is not None:
            meta["ex_div_adjusted"] = True
            meta["ex_date"] = ex_date_sell.isoformat() if ex_date_sell else None
            meta["div_amount"] = round(div_amount, 4)
            meta["adjusted_last"] = round(adjusted_last, 4)

        matches.append(
            SorterMatch(
                security_id=row.security_id,
                sorter_id=SORTER_ACTIVE_SELLING,
                sorter_family=SORTER_FAMILY,
                confidence=confidence,
                metadata=meta,
                expires_delta=timedelta(hours=6),
            )
        )

    logger.info("active_selling: %d matches", len(matches))
    return matches


evaluate_active_selling._sorter_id = SORTER_ACTIVE_SELLING


# ---------------------------------------------------------------------------
# Sorter: range_chop
# ---------------------------------------------------------------------------


@registry.register
async def evaluate_range_chop(session: AsyncSession) -> list[SorterMatch]:
    """
    Range / Chop — today's price is consolidating within the 3-day intraday range.

    Fires when ALL of:
      1. price_history contains at least RANGE_CHOP_MIN_OHLCV_DAYS days of high/low data
         within the last 7 calendar days (written daily by fetch_prices.py).
      2. high_3d = max(high of last 3 trading days), low_3d = min(low of last 3 days).
      3. low_3d <= last_price <= high_3d   (price is inside the 3-day range).
      4. Band width (high_3d - low_3d) / low_3d ≤ RANGE_CHOP_MAX_3D_BAND_PCT (2%).
         Stocks with a wider 3-day band have been volatile — not truly range-bound.

    Mutual exclusion:
      A stock in range_chop is removed from active_buying, active_selling, and
      abnormal_price by the sorter engine's post-processing step.

    Confidence levels by band tightness:
      high   — band < 0.5%  (very tight, clear consolidation)
      medium — band 0.5-1.2%
      low    — band 1.2-2.0%
    """
    evaluate_range_chop._sorter_id = SORTER_RANGE_CHOP

    _, metrics_by_sec, history_by_sec, _, yesterday_by_sec = await _load_behavioral_data(session)

    # Load live prices (last + liquidity guard)
    price_stmt = (
        select(Security.id.label("security_id"), Price.last, Price.avg_volume_10d)
        .join(Price, Price.security_id == Security.id)
        .where(Security.is_active.is_(True))
    )
    price_rows = {row.security_id: row for row in (await session.execute(price_stmt)).all()}

    # Only use OHLCV data from the last 7 calendar days (staleness guard)
    ohlcv_cutoff = date.today() - timedelta(days=7)

    matches: list[SorterMatch] = []

    for sec_id, history in history_by_sec.items():
        price_row = price_rows.get(sec_id)
        if not price_row or price_row.last is None:
            continue
        if not _passes_liquidity_guard(price_row.avg_volume_10d):
            continue

        last_f = float(price_row.last)

        # Collect last 3 trading days that have real intraday high/low data.
        # Require high > low to exclude after-market-close snapshots where FMP
        # returns day_high == day_low == closing_price (no intraday variation).
        recent_ohlcv = [
            (d, h, l)
            for d, h, l, _c in history
            if h is not None and l is not None and h > l and d >= ohlcv_cutoff
        ][-3:]  # take only the 3 most recent qualifying days

        if len(recent_ohlcv) < RANGE_CHOP_MIN_OHLCV_DAYS:
            continue  # insufficient real intraday data

        high_3d = max(h for _, h, l in recent_ohlcv)
        low_3d = min(l for _, h, l in recent_ohlcv)

        if low_3d <= 0:
            continue

        # Gate 1: price must be WITHIN the 3-day range
        if not (low_3d <= last_f <= high_3d):
            continue

        band_pct = (high_3d - low_3d) / low_3d

        # Gate 2: range must not be too wide (wide = volatile, not consolidating)
        if band_pct > RANGE_CHOP_MAX_3D_BAND_PCT:
            continue

        # Confidence by band tightness
        if band_pct < 0.005:
            confidence = "high"
        elif band_pct < 0.012:
            confidence = "medium"
        else:
            confidence = "low"

        meta: dict = {
            "high_3d": round(high_3d, 4),
            "low_3d": round(low_3d, 4),
            "range_pct_3d": round(band_pct * 100, 4),
            "last": round(last_f, 4),
            "data_days": len(recent_ohlcv),
        }
        # Add RSI as supplementary context (not a gate)
        cm = metrics_by_sec.get(sec_id)
        if cm is not None and cm.rsi_14 is not None:
            meta["rsi_14"] = round(float(cm.rsi_14), 2)

        matches.append(
            SorterMatch(
                security_id=sec_id,
                sorter_id=SORTER_RANGE_CHOP,
                sorter_family=SORTER_FAMILY,
                confidence=confidence,
                metadata=meta,
                expires_delta=timedelta(hours=6),
            )
        )

    logger.info("range_chop: %d matches", len(matches))
    return matches


evaluate_range_chop._sorter_id = SORTER_RANGE_CHOP


# ---------------------------------------------------------------------------
# Sorter: abnormal_price
# ---------------------------------------------------------------------------


@registry.register
async def evaluate_abnormal_price(session: AsyncSession) -> list[SorterMatch]:
    """
    Abnormal Price Behavior.

    Fires when either:
      A. |today_change_pct| > mean_20d + ABNORMAL_STDDEV_MULTIPLIER * stddev_20d
         (more than 2.5σ from 20-day mean of daily returns)
      B. Price breaks 52-week high or low (last >= high_52w or last <= low_52w)

    Confidence:
      - high: 52w break
      - high: statistical outlier with |z-score| > 3
      - medium: statistical outlier with 2.5 ≤ |z-score| < 3
    """
    evaluate_abnormal_price._sorter_id = SORTER_ABNORMAL_PRICE

    price_stmt = (
        select(
            Security.id.label("security_id"),
            Price.last,
            Price.change_pct,
            Price.avg_volume_10d,
            Price.high_52w,
            Price.low_52w,
        )
        .join(Price, Price.security_id == Security.id)
        .where(Security.is_active.is_(True))
    )
    price_rows = (await session.execute(price_stmt)).all()

    metrics_stmt = select(CalculatedMetric)
    metrics_by_sec: dict[int, CalculatedMetric] = {
        cm.security_id: cm
        for cm in (await session.execute(metrics_stmt)).scalars().all()
    }

    # price_history for last 21 days to compute 20-day returns
    cutoff = date.today() - timedelta(days=40)
    history_stmt = (
        select(PriceHistory.security_id, PriceHistory.price_date, PriceHistory.close)
        .where(PriceHistory.price_date >= cutoff)
        .order_by(PriceHistory.security_id.asc(), PriceHistory.price_date.asc())
    )
    history_by_sec: dict[int, list[float]] = {}
    for row in (await session.execute(history_stmt)).all():
        if row.close is not None:
            history_by_sec.setdefault(row.security_id, []).append(float(row.close))

    matches: list[SorterMatch] = []

    for row in price_rows:
        if not _passes_liquidity_guard(row.avg_volume_10d):
            continue
        if row.change_pct is None or row.last is None:
            continue

        change_pct_f = float(row.change_pct)
        last_f = float(row.last)
        reasons: list[str] = []
        confidence = "medium"
        z_score: float | None = None

        # 52-week break
        is_52w_high_break = (
            row.high_52w is not None
            and last_f >= float(row.high_52w) * (1.0 - ABNORMAL_52W_TOLERANCE)
        )
        is_52w_low_break = (
            row.low_52w is not None
            and last_f <= float(row.low_52w) * (1.0 + ABNORMAL_52W_TOLERANCE)
        )
        if is_52w_high_break:
            reasons.append("52w_high_break")
            confidence = "high"
        if is_52w_low_break:
            reasons.append("52w_low_break")
            confidence = "high"

        # Statistical outlier
        cm = metrics_by_sec.get(row.security_id)
        closes = history_by_sec.get(row.security_id, [])
        if len(closes) >= ABNORMAL_MIN_STDDEV_DAYS + 1:
            returns = [
                (closes[i] / closes[i - 1] - 1.0) * 100.0
                for i in range(1, len(closes))
                if closes[i - 1] > 0
            ]
            returns_20 = returns[-20:] if len(returns) >= 20 else returns
            if len(returns_20) >= ABNORMAL_MIN_STDDEV_DAYS:
                mean_r = sum(returns_20) / len(returns_20)
                variance = sum((r - mean_r) ** 2 for r in returns_20) / len(returns_20)
                stddev_r = math.sqrt(variance)
                if stddev_r > 0:
                    z_score = (change_pct_f - mean_r) / stddev_r
                    if abs(z_score) >= ABNORMAL_STDDEV_MULTIPLIER:
                        reasons.append("statistical_outlier")
                        if abs(z_score) >= 3.0:
                            confidence = "high"
        elif cm is not None and cm.change_pct_stddev_20d is not None:
            stddev_stored = float(cm.change_pct_stddev_20d)
            if stddev_stored > 0 and abs(change_pct_f) > ABNORMAL_STDDEV_MULTIPLIER * stddev_stored:
                reasons.append("statistical_outlier")
                z_score = change_pct_f / stddev_stored

        if not reasons:
            continue

        matches.append(
            SorterMatch(
                security_id=row.security_id,
                sorter_id=SORTER_ABNORMAL_PRICE,
                sorter_family=SORTER_FAMILY,
                confidence=confidence,
                metadata={
                    "reasons": reasons,
                    "change_pct": round(change_pct_f, 4),
                    "last": last_f,
                    "high_52w": float(row.high_52w) if row.high_52w else None,
                    "low_52w": float(row.low_52w) if row.low_52w else None,
                    "z_score": round(z_score, 2) if z_score is not None else None,
                },
                expires_delta=timedelta(hours=24),
            )
        )

    logger.info("abnormal_price: %d matches", len(matches))
    return matches


evaluate_abnormal_price._sorter_id = SORTER_ABNORMAL_PRICE


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------


def _passes_liquidity_guard(avg_volume_10d) -> bool:
    """Return False for illiquid securities (avg daily volume < MIN_AVG_VOLUME)."""
    if avg_volume_10d is None:
        return False
    return float(avg_volume_10d) >= MIN_AVG_VOLUME


def _signals_to_confidence(signals: list[str]) -> str | None:
    """Map signal count → confidence level, or None if threshold not met."""
    n = len(signals)
    if n >= 3:
        return "high"
    if n >= 2:
        return "medium"
    return None


def _volume_ratio(volume, avg_volume_10d) -> float | None:
    if volume is None or avg_volume_10d is None or float(avg_volume_10d) <= 0:
        return None
    return float(volume) / float(avg_volume_10d)
