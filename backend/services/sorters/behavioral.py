"""
Behavioral sorters — price/volume pattern detection.

Phase 2 sorters:
  active_buying   — directional buying pressure via hybrid gate (see below) + confirmation signals
  active_selling  — directional selling pressure via hybrid gate + confirmation signals
  range_chop      — last price inside 3-day intraday high-low band from price_history; band ≤2% wide;
                    engine drops buying/selling/abnormal for the same security
  abnormal_price  — price move > 3.0 stddev from 20d mean, OR 52w high/low break

Hybrid gate for buying/selling (redesigned for preferred-stock behaviour):
  The old "must break yesterday's intraday high/low" gate was too strict for preferreds —
  they routinely trade in $0.01-$0.05 bands, so genuine directional moves rarely crossed
  yesterday's extremes. The new gate passes a stock if EITHER condition is true AND
  change_pct agrees with the direction:

    Gate A — intraday position:
      Today's last sits near the extreme of today's own dayHigh-dayLow range.
      buying  → intraday_pos ≥ INTRADAY_POS_BUYING_MIN (upper 30% of today's range)
      selling → intraday_pos ≤ INTRADAY_POS_SELLING_MAX (lower 30% of today's range)

    Gate B — signed z-score:
      Today's change_pct is statistically unusual for this stock (≥ ±1.0σ of 20-day returns).
      buying  → z_score ≥ +MIN_SIGNED_Z_BUYING
      selling → z_score ≤ -MIN_SIGNED_Z_SELLING

  Plus: direction consistency (change_pct > 0 for buying, < 0 for selling) and a
  volume-participation floor (volume / avg_volume_10d ≥ MIN_VOL_RATIO_BUYING_SELLING)
  to filter near-zero-activity days.

  Confidence is then scored by counting confirmation signals (volume spike, spread
  narrowing/widening, SMA-20 position, meaningful change_pct magnitude, strong z-score).

Ex-dividend adjustment:
  On ex-div day a preferred stock drops by roughly the dividend amount (e.g. -$0.50).
  We add back the dividend dollar amount before computing intraday position / change_pct
  so the gate is not tripped by the mechanical ex-div drop:

    adjusted_last = last_price + dividend_amount   (cash adjustment, not % adjustment)

  Window: today OR within POST_EXDIV_DAYS calendar days after ex-date.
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

# active_buying / active_selling — hybrid gate (intraday position OR signed z-score)
# Gate A: intraday position in today's dayHigh-dayLow range
INTRADAY_POS_BUYING_MIN = 0.70     # buying:  (last - day_low) / (day_high - day_low) ≥ 0.70
INTRADAY_POS_SELLING_MAX = 0.30    # selling: (last - day_low) / (day_high - day_low) ≤ 0.30
# Gate B: signed z-score vs 20-day return distribution
MIN_SIGNED_Z_BUYING = 1.0          # buying:  z ≥ +1.0σ (unusual upside for this stock)
MIN_SIGNED_Z_SELLING = 1.0         # selling: z ≤ -1.0σ (unusual downside for this stock)

# Direction consistency — change_pct must agree with the claimed direction
DIRECTION_MIN_CHANGE_PCT = 0.01    # absolute floor: |change_pct| > 0.01% (filters exact-zero moves)

# Volume participation gate — applies to both buying and selling
MIN_VOL_RATIO_BUYING_SELLING = 0.7 # volume must be ≥ 70% of avg_volume_10d

# Confidence signal thresholds (each satisfied signal counts toward high/medium/low)
MEANINGFUL_CHANGE_PCT = 0.25       # |change_pct| ≥ 0.25% → "meaningful_change_pct" signal
UNUSUAL_Z_SIGNAL = 1.5             # |z_score| ≥ 1.5σ → "unusual_z_score" signal
VOL_SPIKE_SIGNAL = 1.5             # volume / avg_volume_10d > 1.5× → "volume_spike" signal
STRONG_INTRADAY_POS = 0.85         # intraday_pos ≥ 0.85 (buying) / ≤ 0.15 (selling) → "extreme_intraday_pos"
SPREAD_NARROWING_FACTOR = 0.80     # spread < 80% of 5d avg → "spread_narrowing" (buying)
SPREAD_WIDENING_FACTOR = 1.20      # spread > 120% of 5d avg → "spread_widening" (selling)

# range_chop
# Stock is range-bound when today's last price sits within the 3-day intraday high-low
# band (max-high / min-low across last 3 trading days from price_history).
# The band width cap prevents classifying genuinely volatile stocks as consolidating.
RANGE_CHOP_MAX_3D_BAND_PCT = 0.0075  # ≤ 0.75% 3-day high-low band → range-bound
                                      # (was 2.0% — too loose for fixed-income instruments;
                                      #  most preferreds fit within 2% naturally)
RANGE_CHOP_MAX_VOLUME_RATIO = 1.2    # volume / avg_volume_10d must be ≤ 1.2 (low volume = true chop)
RANGE_CHOP_MIN_OHLCV_DAYS = 2        # need at least 2 days with real intraday high > low
                                      # (1-day data fetched after market close has high==low)

# abnormal_price — truly unusual only; everyday drift does not qualify
ABNORMAL_STDDEV_MULTIPLIER = 3.0        # |change_pct| > mean + 3.0σ (was 2.5 — raised to reduce volume)
ABNORMAL_HIGH_CONF_STDDEV = 4.0         # |z-score| ≥ 4.0σ → high confidence (was 3.0)
ABNORMAL_MIN_STDDEV_DAYS = 10
ABNORMAL_52W_TOLERANCE = 0.0005         # price must be within 0.05% of self-derived 52w high/low
ABNORMAL_52W_MIN_CHANGE_PCT = 0.25      # stock must actually move ≥ 0.25% today to count as a break
ABNORMAL_52W_MIN_HISTORY_DAYS = 200     # require ≥ 200 trading days of our own price_history before
                                         # firing a 52w break — protects against thin / partial backfills
ABNORMAL_52W_LOOKBACK_CAL_DAYS = 380    # calendar-day window for computing self-derived 52w from
                                         # our price_history (≈ 252 trading days + weekend/holiday buffer)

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
    Active Buying Pressure — hybrid gate.

    Direction floor: change_pct (ex-div adjusted) must be positive.
    Volume floor:    volume / avg_volume_10d ≥ MIN_VOL_RATIO_BUYING_SELLING.

    Gate passes if EITHER:
      A. Intraday position ≥ INTRADAY_POS_BUYING_MIN   (upper 30% of today's dayHigh-dayLow range)
      B. Signed z-score  ≥ +MIN_SIGNED_Z_BUYING        (≥ +1.0σ on 20-day return distribution)

    Confidence signals (counted after gate passes):
      - meaningful_change_pct: change_pct ≥ MEANINGFUL_CHANGE_PCT (0.25%)
      - unusual_z_score:       z_score ≥ UNUSUAL_Z_SIGNAL (1.5σ)
      - volume_spike:          volume / avg_volume_10d > VOL_SPIKE_SIGNAL (1.5×)
      - extreme_intraday_pos:  intraday_pos ≥ STRONG_INTRADAY_POS (0.85)
      - spread_narrowing:      current spread < avg_spread_5d * SPREAD_NARROWING_FACTOR
      - above_sma20:           last > SMA-20

    Confidence: high if ≥3 signals; medium if 2; low if 1; skip if 0.
    """
    evaluate_active_buying._sorter_id = SORTER_ACTIVE_BUYING

    price_rows, metrics_by_sec, history_by_sec, exdiv_by_sec, _yesterday_by_sec = await _load_behavioral_data(session)
    matches: list[SorterMatch] = []

    for row in price_rows:
        if not _passes_liquidity_guard(row.avg_volume_10d):
            continue
        if row.last is None or row.change_pct is None:
            continue

        last_f = float(row.last)
        change_pct_f = float(row.change_pct)

        # Ex-dividend adjustment: add back the dividend dollar amount. This does not
        # change change_pct (FMP's change_pct uses today's open as a rough ex-div base
        # already), but it keeps the intraday-position calculation honest when dayLow
        # was printed pre-ex-div fill.
        exdiv_info = exdiv_by_sec.get(row.security_id)
        div_amount: float = 0.0
        ex_date: date | None = None
        if exdiv_info is not None:
            ex_date, div_amount = exdiv_info
        adjusted_last = last_f + div_amount

        # Direction floor: change_pct must be positive (with small absolute floor to ignore
        # exact-zero moves from FMP rounding)
        if change_pct_f <= DIRECTION_MIN_CHANGE_PCT:
            continue

        # Volume participation floor — filters out near-zero-activity days
        if row.volume is None or row.avg_volume_10d is None or float(row.avg_volume_10d) <= 0:
            continue
        vol_ratio = float(row.volume) / float(row.avg_volume_10d)
        if vol_ratio < MIN_VOL_RATIO_BUYING_SELLING:
            continue

        # Gate A: intraday position in today's dayHigh-dayLow range
        today_range = _today_intraday(history_by_sec.get(row.security_id, []))
        intraday_pos: float | None = None
        if today_range is not None:
            day_high, day_low = today_range
            intraday_pos = _intraday_position(adjusted_last, day_high, day_low)
        gate_a_pass = intraday_pos is not None and intraday_pos >= INTRADAY_POS_BUYING_MIN

        # Gate B: signed z-score
        z_score = _compute_z_score(
            change_pct_f=change_pct_f,
            closes=[c for _d, _h, _l, c in history_by_sec.get(row.security_id, []) if c is not None],
        )
        gate_b_pass = z_score is not None and z_score >= MIN_SIGNED_Z_BUYING

        if not (gate_a_pass or gate_b_pass):
            continue

        # ── Confidence signals ────────────────────────────────────────────────
        signals: list[str] = []
        cm = metrics_by_sec.get(row.security_id)

        if change_pct_f >= MEANINGFUL_CHANGE_PCT:
            signals.append("meaningful_change_pct")
        if z_score is not None and z_score >= UNUSUAL_Z_SIGNAL:
            signals.append("unusual_z_score")
        if vol_ratio > VOL_SPIKE_SIGNAL:
            signals.append("volume_spike")
        if intraday_pos is not None and intraday_pos >= STRONG_INTRADAY_POS:
            signals.append("extreme_intraday_pos")

        if cm is not None and cm.bid_ask_spread is not None and cm.avg_bid_ask_spread_5d is not None:
            if float(cm.bid_ask_spread) < float(cm.avg_bid_ask_spread_5d) * SPREAD_NARROWING_FACTOR:
                signals.append("spread_narrowing")
        elif row.bid is not None and row.ask is not None and cm is not None and cm.avg_bid_ask_spread_5d is not None:
            mid = (float(row.bid) + float(row.ask)) / 2.0
            if mid > 0:
                current_spread = (float(row.ask) - float(row.bid)) / mid * 100.0
                if current_spread < float(cm.avg_bid_ask_spread_5d) * SPREAD_NARROWING_FACTOR:
                    signals.append("spread_narrowing")

        if cm is not None and cm.sma_20 is not None and last_f > float(cm.sma_20):
            signals.append("above_sma20")

        if not signals:
            # Gate passed but no confirmations — skip to keep signal-to-noise high
            continue

        confidence = "high" if len(signals) >= 3 else ("medium" if len(signals) == 2 else "low")

        meta: dict = {
            "signals": signals,
            "gate": "intraday_pos" if gate_a_pass else "z_score",
            "last": round(last_f, 4),
            "change_pct": round(change_pct_f, 4),
            "intraday_pos": round(intraday_pos, 3) if intraday_pos is not None else None,
            "day_high": round(today_range[0], 4) if today_range else None,
            "day_low": round(today_range[1], 4) if today_range else None,
            "z_score": round(z_score, 2) if z_score is not None else None,
            "volume_ratio": round(vol_ratio, 2),
            "sma_20": float(cm.sma_20) if cm and cm.sma_20 else None,
            "bid_ask_spread": float(cm.bid_ask_spread) if cm and cm.bid_ask_spread else None,
            "avg_bid_ask_spread_5d": float(cm.avg_bid_ask_spread_5d) if cm and cm.avg_bid_ask_spread_5d else None,
        }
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
    Active Selling Pressure — hybrid gate.

    Direction floor: change_pct (ex-div adjusted) must be negative.
    Volume floor:    volume / avg_volume_10d ≥ MIN_VOL_RATIO_BUYING_SELLING.

    Gate passes if EITHER:
      A. Intraday position ≤ INTRADAY_POS_SELLING_MAX  (lower 30% of today's dayHigh-dayLow range)
      B. Signed z-score  ≤ -MIN_SIGNED_Z_SELLING       (≤ -1.0σ on 20-day return distribution)

    Confidence signals (counted after gate passes):
      - meaningful_change_pct: change_pct ≤ -MEANINGFUL_CHANGE_PCT (-0.25%)
      - unusual_z_score:       z_score ≤ -UNUSUAL_Z_SIGNAL (-1.5σ)
      - volume_spike:          volume / avg_volume_10d > VOL_SPIKE_SIGNAL (1.5×)
      - extreme_intraday_pos:  intraday_pos ≤ (1 - STRONG_INTRADAY_POS) = 0.15
      - spread_widening:       current spread > avg_spread_5d * SPREAD_WIDENING_FACTOR
      - below_sma20:           last < SMA-20

    Confidence: high if ≥3 signals; medium if 2; low if 1; skip if 0.
    """
    evaluate_active_selling._sorter_id = SORTER_ACTIVE_SELLING

    price_rows, metrics_by_sec, history_by_sec, exdiv_by_sec, _yesterday_by_sec = await _load_behavioral_data(session)
    matches: list[SorterMatch] = []

    for row in price_rows:
        if not _passes_liquidity_guard(row.avg_volume_10d):
            continue
        if row.last is None or row.change_pct is None:
            continue

        last_f = float(row.last)
        change_pct_f = float(row.change_pct)

        exdiv_info = exdiv_by_sec.get(row.security_id)
        div_amount: float = 0.0
        ex_date_sell: date | None = None
        if exdiv_info is not None:
            ex_date_sell, div_amount = exdiv_info
        adjusted_last = last_f + div_amount

        # Direction floor: change_pct must be negative
        if change_pct_f >= -DIRECTION_MIN_CHANGE_PCT:
            continue

        # Volume participation floor
        if row.volume is None or row.avg_volume_10d is None or float(row.avg_volume_10d) <= 0:
            continue
        vol_ratio = float(row.volume) / float(row.avg_volume_10d)
        if vol_ratio < MIN_VOL_RATIO_BUYING_SELLING:
            continue

        # Gate A: intraday position
        today_range = _today_intraday(history_by_sec.get(row.security_id, []))
        intraday_pos: float | None = None
        if today_range is not None:
            day_high, day_low = today_range
            intraday_pos = _intraday_position(adjusted_last, day_high, day_low)
        gate_a_pass = intraday_pos is not None and intraday_pos <= INTRADAY_POS_SELLING_MAX

        # Gate B: signed z-score
        z_score = _compute_z_score(
            change_pct_f=change_pct_f,
            closes=[c for _d, _h, _l, c in history_by_sec.get(row.security_id, []) if c is not None],
        )
        gate_b_pass = z_score is not None and z_score <= -MIN_SIGNED_Z_SELLING

        if not (gate_a_pass or gate_b_pass):
            continue

        # ── Confidence signals ────────────────────────────────────────────────
        signals: list[str] = []
        cm = metrics_by_sec.get(row.security_id)

        if change_pct_f <= -MEANINGFUL_CHANGE_PCT:
            signals.append("meaningful_change_pct")
        if z_score is not None and z_score <= -UNUSUAL_Z_SIGNAL:
            signals.append("unusual_z_score")
        if vol_ratio > VOL_SPIKE_SIGNAL:
            signals.append("volume_spike")
        if intraday_pos is not None and intraday_pos <= (1.0 - STRONG_INTRADAY_POS):
            signals.append("extreme_intraday_pos")

        if cm is not None and cm.bid_ask_spread is not None and cm.avg_bid_ask_spread_5d is not None:
            if float(cm.bid_ask_spread) > float(cm.avg_bid_ask_spread_5d) * SPREAD_WIDENING_FACTOR:
                signals.append("spread_widening")
        elif row.bid is not None and row.ask is not None and cm is not None and cm.avg_bid_ask_spread_5d is not None:
            mid = (float(row.bid) + float(row.ask)) / 2.0
            if mid > 0:
                current_spread = (float(row.ask) - float(row.bid)) / mid * 100.0
                if current_spread > float(cm.avg_bid_ask_spread_5d) * SPREAD_WIDENING_FACTOR:
                    signals.append("spread_widening")

        if cm is not None and cm.sma_20 is not None and last_f < float(cm.sma_20):
            signals.append("below_sma20")

        if not signals:
            continue

        confidence = "high" if len(signals) >= 3 else ("medium" if len(signals) == 2 else "low")

        meta: dict = {
            "signals": signals,
            "gate": "intraday_pos" if gate_a_pass else "z_score",
            "last": round(last_f, 4),
            "change_pct": round(change_pct_f, 4),
            "intraday_pos": round(intraday_pos, 3) if intraday_pos is not None else None,
            "day_high": round(today_range[0], 4) if today_range else None,
            "day_low": round(today_range[1], 4) if today_range else None,
            "z_score": round(z_score, 2) if z_score is not None else None,
            "volume_ratio": round(vol_ratio, 2),
            "sma_20": float(cm.sma_20) if cm and cm.sma_20 else None,
            "bid_ask_spread": float(cm.bid_ask_spread) if cm and cm.bid_ask_spread else None,
            "avg_bid_ask_spread_5d": float(cm.avg_bid_ask_spread_5d) if cm and cm.avg_bid_ask_spread_5d else None,
        }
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

    # Load live prices (last + volume + liquidity guard).
    # Gate 3 and the metadata both need Price.volume; selecting it here avoids the
    # AttributeError observed in production where price_row.volume was accessed but
    # never selected.
    price_stmt = (
        select(
            Security.id.label("security_id"),
            Price.last,
            Price.volume,
            Price.avg_volume_10d,
        )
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

        # Gate 2: range must be tight (0.75% cap — preferred stocks in true consolidation
        # sit in very narrow bands; 2% was too loose and caught half the universe)
        if band_pct > RANGE_CHOP_MAX_3D_BAND_PCT:
            continue

        # Gate 3: volume must be near or below average — elevated volume means there is
        # activity happening, which belongs in active_buying/selling or unusual_vol sorters
        if price_row.volume is not None and price_row.avg_volume_10d is not None:
            vol_ratio = float(price_row.volume) / float(price_row.avg_volume_10d)
            if vol_ratio > RANGE_CHOP_MAX_VOLUME_RATIO:
                continue  # elevated volume → not true consolidation

        # Confidence by band tightness
        if band_pct < 0.002:
            confidence = "high"
        elif band_pct < 0.005:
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
        if price_row.volume is not None and price_row.avg_volume_10d is not None:
            meta["volume_ratio"] = round(float(price_row.volume) / float(price_row.avg_volume_10d), 2)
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
    Abnormal Price Behavior — truly unusual moves only.

    Data sources (to avoid FMP data-quality issues):
      - 52w high/low: SELF-DERIVED from max/min of our own price_history.close over
        the last ~252 PRIOR trading days (today's row is excluded — fetch_prices
        overwrites it with the current intraday last every 5 min, so including it
        would make the break test trivially satisfied). FMP's yearHigh/yearLow is
        ignored for gating because it's often stale or locked onto phantom intraday
        prints for thinly-traded preferreds. Stored in metadata for reference only.
      - Statistical outlier: change_pct z-score vs the stock's own 20-day return
        distribution (computed from prior-day closes only).

    Ex-dividend adjustment:
      On the ex-date (or within POST_EXDIV_DAYS after) the mechanical dividend drop
      shows as a large negative change_pct (roughly −yield% on quarterly payers).
      That is not abnormal behaviour — it is accounting. We back out the mechanical
      drop before measuring abnormality:

        div_yield_pct       = (div_amount / yesterday_close) * 100
        adjusted_change_pct = change_pct + div_yield_pct   # add back the drop

      The z-score is then computed on adjusted_change_pct. For the 52w-low check,
      we compare (last + div_amount) against our self-derived 52w low.

    Fires when either:
      A. |adjusted_change_pct| > ABNORMAL_STDDEV_MULTIPLIER * stddev_20d (3.0σ)
      B. 52w high break: last > our_52w_high * (1 - tolerance) AND
                         adjusted_change_pct ≥ +ABNORMAL_52W_MIN_CHANGE_PCT (signed) AND
                         we have ≥ ABNORMAL_52W_MIN_HISTORY_DAYS of PRIOR-day history
      C. 52w low break:  adjusted_last < our_52w_low * (1 + tolerance) AND
                         adjusted_change_pct ≤ -ABNORMAL_52W_MIN_CHANGE_PCT (signed)
                         (ex-div-adjusted last is used so a mechanical ex-div drop
                         does not print a false new low)

    Confidence:
      - high: 52w break (B or C)
      - high: statistical outlier with |z-score| ≥ ABNORMAL_HIGH_CONF_STDDEV (4.0σ)
      - medium: statistical outlier with 3.0 ≤ |z-score| < 4.0

    Mutual exclusion: sorter_engine drops an abnormal_price match if the same
    security also matched active_buying or active_selling — unless this match is
    specifically a 52w break.
    """
    evaluate_abnormal_price._sorter_id = SORTER_ABNORMAL_PRICE

    price_stmt = (
        select(
            Security.id.label("security_id"),
            Price.last,
            Price.close,           # yesterday's close (FMP prev_close) — for div-yield calc
            Price.change_pct,
            Price.avg_volume_10d,
            Price.high_52w,        # FMP's rolling 52w — kept in metadata only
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

    # Long history: last ~380 calendar days of PRIOR-day closes for self-derived 52w + z-score.
    #
    # IMPORTANT: we exclude today's row (`price_date < today`) because fetch_prices.py
    # upserts today's row with ph.close = current intraday last every 5 min. If we
    # included it, our_52w_high = max(closes) would include today's last itself, making
    # the break test (last >= our_52w_high * (1 - tolerance)) trivially true on every
    # drift-up day. We want to compare today's last against the max of all PREVIOUS
    # days' closes — that is a genuine new 52w high.
    today = date.today()
    long_cutoff = today - timedelta(days=ABNORMAL_52W_LOOKBACK_CAL_DAYS)
    history_stmt = (
        select(PriceHistory.security_id, PriceHistory.price_date, PriceHistory.close)
        .where(
            PriceHistory.price_date >= long_cutoff,
            PriceHistory.price_date < today,
        )
        .order_by(PriceHistory.security_id.asc(), PriceHistory.price_date.asc())
    )
    history_by_sec: dict[int, list[float]] = {}
    for row in (await session.execute(history_stmt)).all():
        if row.close is not None:
            history_by_sec.setdefault(row.security_id, []).append(float(row.close))

    # Ex-dividend window: today or last POST_EXDIV_DAYS — used to back out the
    # mechanical drop from change_pct / last before abnormality scoring.
    exdiv_cutoff = date.today() - timedelta(days=POST_EXDIV_DAYS)
    exdiv_stmt = (
        select(Dividend.security_id, Dividend.ex_date, Dividend.amount)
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

    matches: list[SorterMatch] = []

    for row in price_rows:
        if not _passes_liquidity_guard(row.avg_volume_10d):
            continue
        if row.change_pct is None or row.last is None:
            continue

        change_pct_f = float(row.change_pct)
        last_f = float(row.last)

        # ── Ex-dividend adjustment ─────────────────────────────────────────────
        exdiv_info = exdiv_by_sec.get(row.security_id)
        div_amount: float = 0.0
        ex_date: date | None = None
        div_yield_pct: float = 0.0
        if exdiv_info is not None:
            ex_date, div_amount = exdiv_info
            # Use yesterday's close (FMP prev_close on Price.close) as the base.
            yesterday_close = float(row.close) if row.close is not None else None
            if yesterday_close is not None and yesterday_close > 0:
                div_yield_pct = (div_amount / yesterday_close) * 100.0

        adjusted_change_pct = change_pct_f + div_yield_pct
        adjusted_last_for_low = last_f + div_amount  # for 52w-low compare only

        reasons: list[str] = []
        confidence = "medium"
        z_score: float | None = None

        # ── Self-derived 52w high/low from our own price_history closes ───────
        closes = history_by_sec.get(row.security_id, [])
        our_52w_high: float | None = None
        our_52w_low: float | None = None
        has_52w_history = len(closes) >= ABNORMAL_52W_MIN_HISTORY_DAYS
        if has_52w_history:
            our_52w_high = max(closes)
            our_52w_low = min(closes)

        # FMP values — kept for metadata transparency, not used for gating
        fmp_high_52w = float(row.high_52w) if row.high_52w is not None else None
        fmp_low_52w = float(row.low_52w) if row.low_52w is not None else None

        # 52w high break — uses self-derived high (max of PRIOR-day closes) only.
        # Direction guard: require an actual up-move today (signed, not abs) so we
        # don't label a big down-day at the high area as a "52W HIGH".
        if (
            has_52w_history
            and our_52w_high is not None
            and our_52w_high > 0
            and last_f > our_52w_high * (1.0 - ABNORMAL_52W_TOLERANCE)
            and adjusted_change_pct >= ABNORMAL_52W_MIN_CHANGE_PCT
        ):
            reasons.append("52w_high_break")
            confidence = "high"

        # 52w low break — compare ex-div-adjusted last so we don't print a new
        # false 52w low caused purely by the mechanical ex-div drop.
        # Direction guard: require an actual down-move today (signed, not abs).
        if (
            has_52w_history
            and our_52w_low is not None
            and our_52w_low > 0
            and adjusted_last_for_low < our_52w_low * (1.0 + ABNORMAL_52W_TOLERANCE)
            and adjusted_change_pct <= -ABNORMAL_52W_MIN_CHANGE_PCT
        ):
            reasons.append("52w_low_break")
            confidence = "high"

        # ── Statistical outlier on ex-div-adjusted change_pct ─────────────────
        cm = metrics_by_sec.get(row.security_id)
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
                    z_score = (adjusted_change_pct - mean_r) / stddev_r
                    if abs(z_score) >= ABNORMAL_STDDEV_MULTIPLIER:
                        reasons.append("statistical_outlier")
                        if abs(z_score) >= ABNORMAL_HIGH_CONF_STDDEV:
                            confidence = "high"
        elif cm is not None and cm.change_pct_stddev_20d is not None:
            stddev_stored = float(cm.change_pct_stddev_20d)
            if stddev_stored > 0 and abs(adjusted_change_pct) > ABNORMAL_STDDEV_MULTIPLIER * stddev_stored:
                reasons.append("statistical_outlier")
                z_score = adjusted_change_pct / stddev_stored

        if not reasons:
            continue

        meta: dict = {
            "reasons": reasons,
            "change_pct": round(change_pct_f, 4),
            "last": last_f,
            "z_score": round(z_score, 2) if z_score is not None else None,
            # Self-derived 52w — the values we actually gate on
            "our_52w_high": round(our_52w_high, 4) if our_52w_high is not None else None,
            "our_52w_low": round(our_52w_low, 4) if our_52w_low is not None else None,
            "history_days": len(closes),
            # FMP values shown for transparency only
            "fmp_high_52w": fmp_high_52w,
            "fmp_low_52w": fmp_low_52w,
        }
        if exdiv_info is not None:
            meta["ex_div_adjusted"] = True
            meta["ex_date"] = ex_date.isoformat() if ex_date else None
            meta["div_amount"] = round(div_amount, 4)
            meta["div_yield_pct"] = round(div_yield_pct, 4)
            meta["adjusted_change_pct"] = round(adjusted_change_pct, 4)

        matches.append(
            SorterMatch(
                security_id=row.security_id,
                sorter_id=SORTER_ABNORMAL_PRICE,
                sorter_family=SORTER_FAMILY,
                confidence=confidence,
                metadata=meta,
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


def _today_intraday(
    history: list[tuple[date, float | None, float | None, float | None]],
) -> tuple[float, float] | None:
    """
    Return (day_high, day_low) for today's row in price_history, if intraday range exists.

    fetch_prices.py writes today's row with high/low populated from FMP dayHigh/dayLow.
    Returns None if today's row is missing, incomplete, or collapsed (high == low — happens
    right after market close when FMP returns a single snapshot).
    """
    today = date.today()
    for d, h, l, _c in history:
        if d == today and h is not None and l is not None and h > l:
            return (float(h), float(l))
    return None


def _intraday_position(last: float, day_high: float, day_low: float) -> float | None:
    """
    Normalised position within today's dayHigh-dayLow range.

        0.0 = at today's low
        1.0 = at today's high

    Returns None if range is degenerate (high <= low).
    """
    if day_high <= day_low:
        return None
    return (last - day_low) / (day_high - day_low)


def _compute_z_score(
    change_pct_f: float | None,
    closes: list[float],
    min_days: int = 10,
) -> float | None:
    """
    Compute z-score of today's change_pct relative to the stock's 20-day return
    distribution: z = (change_pct - mean_20d) / stddev_20d.

    Returns None when there is insufficient history or stddev is zero.
    This is the same statistic shown in abnormal_price as "Z=2.8σ".
    """
    if change_pct_f is None or len(closes) < min_days + 1:
        return None
    returns = [
        (closes[i] / closes[i - 1] - 1.0) * 100.0
        for i in range(1, len(closes))
        if closes[i - 1] > 0
    ]
    window = returns[-20:] if len(returns) >= 20 else returns
    if len(window) < min_days:
        return None
    mean_r = sum(window) / len(window)
    variance = sum((r - mean_r) ** 2 for r in window) / len(window)
    stddev_r = math.sqrt(variance)
    if stddev_r <= 0:
        return None
    return (change_pct_f - mean_r) / stddev_r
