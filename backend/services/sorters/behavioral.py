"""
Behavioral sorters — price/volume pattern detection.

Phase 2 sorters:
  active_buying   — price up + volume spike + spread narrowing + above SMA20
  active_selling  — price down + volume spike + spread widening + below SMA20
  range_chop      — tight 5-day price range + RSI 40-60 (consolidation / no signal)
  abnormal_price  — price move > 2 stddev from 20d mean, OR 52w high/low break

Preferred stock thresholds deliberately differ from common stocks:
  - Lower change_pct threshold (0.3% is meaningful; vs 1%+ for large-cap commons)
  - Lower volume ratio (2x is significant for thin-liquidity instruments)
  - Spread signals only fire when avg_bid_ask_spread_5d is available
  - Thin liquidity guard: skip when avg_volume_10d < MIN_AVG_VOLUME

Ex-dividend adjustment:
  On ex-div day a preferred stock drops by roughly the dividend amount (e.g. -2%).
  Without adjustment, active_selling fires on every quarterly payer even when the
  stock actually held above the ex-div gap.  We adjust:

    adjusted_change_pct = raw_change_pct + (dividend_amount / last_price * 100)

  Rules:
    - active_selling:  use adjusted_change_pct.  If adjusted >= -threshold, suppress.
    - active_buying:   on ex-div day OR within POST_EXDIV_DAYS after ex-div, use
                       adjusted_change_pct as the price signal and annotate with
                       "post_exdiv_buying" if the adjusted move is positive.
    - range_chop / abnormal_price: unaffected (they use price_history, not intraday %).
"""

from __future__ import annotations

import logging
import math
from datetime import date, timedelta

from sqlalchemy import select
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
# Calibrated 2026-04 backtest: 0.3%/2x produced ~111/day (too noisy).
# Raising to 0.5%/3x brings estimate to ~20-25/day.
PRICE_MOVE_THRESHOLD_PCT = 0.5        # % change_pct that counts as a "meaningful move"
VOLUME_RATIO_THRESHOLD = 3.0          # volume / avg_volume_10d (matches unusual_vol threshold)
SPREAD_NARROWING_FACTOR = 0.80        # spread < 80% of baseline → "narrowing"
SPREAD_WIDENING_FACTOR = 1.20         # spread > 120% of baseline → "widening"

# range_chop
# Calibrated 2026-04 backtest: 2% band produced 344/day (too noisy — ~50% of universe).
# Tightening to 0.8% and narrowing RSI band drops estimate to target range.
RANGE_CHOP_MAX_BAND_PCT = 0.008       # ≤ 0.8% 5-day range = tight consolidation
RANGE_CHOP_RSI_LOW = 44.0             # tighter neutral band
RANGE_CHOP_RSI_HIGH = 56.0
RANGE_CHOP_MIN_DAYS = 5               # require at least 5 price_history rows

# abnormal_price
# Calibrated 2026-04 backtest: 2x stddev produced 62.6/day (above target 5-30).
# Raising to 2.5x and tightening 52w tolerance drops to ~20-25/day.
ABNORMAL_STDDEV_MULTIPLIER = 2.5      # |change_pct| > mean + 2.5σ
ABNORMAL_MIN_STDDEV_DAYS = 10         # need at least 10 return observations
ABNORMAL_52W_TOLERANCE = 0.0005       # price must be within 0.05% of 52w high/low

# Ex-dividend adjustment
# How many calendar days after ex-date we still treat as "post-ex-div window"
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
    list,  # price rows
    dict[int, CalculatedMetric],  # metrics by security_id
    dict[int, list[tuple[date, float | None]]],  # price_history closes by security_id
    dict[int, tuple[date, float]],  # exdiv_by_sec: security_id → (ex_date, div_amount)
]:
    """Load all data needed for behavioral sorters in a single pass."""
    # Live prices joined with security info
    price_stmt = (
        select(
            Security.id.label("security_id"),
            Security.symbol,
            Price.last,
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

    # Calculated metrics
    metrics_stmt = select(CalculatedMetric)
    metrics_by_sec: dict[int, CalculatedMetric] = {
        cm.security_id: cm
        for cm in (await session.execute(metrics_stmt)).scalars().all()
    }

    # price_history for the last 25 trading days (enough for range_chop and stddev)
    cutoff = date.today() - timedelta(days=40)
    history_stmt = (
        select(
            PriceHistory.security_id,
            PriceHistory.price_date,
            PriceHistory.close,
        )
        .where(PriceHistory.price_date >= cutoff)
        .order_by(PriceHistory.security_id.asc(), PriceHistory.price_date.asc())
    )
    history_by_sec: dict[int, list[tuple[date, float | None]]] = {}
    for row in (await session.execute(history_stmt)).all():
        history_by_sec.setdefault(row.security_id, []).append(
            (row.price_date, row.close)
        )

    # Ex-dividend records: today AND within the post-ex-div window (last POST_EXDIV_DAYS days).
    # We keep the MOST RECENT ex-date per security so the window check is correct.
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
        # Keep only the most recent ex-date per security
        if row.security_id not in exdiv_by_sec:
            exdiv_by_sec[row.security_id] = (row.ex_date, float(row.amount))

    return price_rows, metrics_by_sec, history_by_sec, exdiv_by_sec


# ---------------------------------------------------------------------------
# Sorter: active_buying
# ---------------------------------------------------------------------------


@registry.register
async def evaluate_active_buying(session: AsyncSession) -> list[SorterMatch]:
    """
    Active Buying Pressure.

    Fires when ≥2 of the following 4 signals are present:
      1. change_pct > PRICE_MOVE_THRESHOLD_PCT  (price up)
      2. volume / avg_volume_10d > VOLUME_RATIO_THRESHOLD  (volume spike)
      3. current bid_ask_spread < avg_bid_ask_spread_5d * SPREAD_NARROWING_FACTOR  (narrowing)
      4. last > sma_20  (above 20-day moving average)

    Confidence: high if ≥3 signals, medium if exactly 2.
    """
    evaluate_active_buying._sorter_id = SORTER_ACTIVE_BUYING

    price_rows, metrics_by_sec, _, exdiv_by_sec = await _load_behavioral_data(session)
    matches: list[SorterMatch] = []

    for row in price_rows:
        if not _passes_liquidity_guard(row.avg_volume_10d):
            continue
        if row.change_pct is None or row.last is None:
            continue

        last_f = float(row.last)
        raw_change_pct = float(row.change_pct)

        # Ex-dividend adjustment: add back the dividend to get the true price move
        exdiv_info = exdiv_by_sec.get(row.security_id)
        div_pct: float = 0.0
        ex_date: date | None = None
        post_exdiv_buying = False
        if exdiv_info is not None and last_f > 0:
            ex_date, div_amount = exdiv_info
            div_pct = div_amount / last_f * 100.0

        adjusted_change_pct = raw_change_pct + div_pct

        # For active_buying: use the adjusted change as the price signal.
        # On ex-div day OR within POST_EXDIV_DAYS: holding above the gap = buying.
        if adjusted_change_pct <= 0:
            continue  # even after adjustment, price is still net down

        # Flag if this is a post-ex-div window match
        if ex_date is not None:
            post_exdiv_buying = True

        signals: list[str] = []
        cm = metrics_by_sec.get(row.security_id)

        change_pct_f = adjusted_change_pct
        if change_pct_f > PRICE_MOVE_THRESHOLD_PCT:
            signals.append("price_up")

        if row.volume is not None and row.avg_volume_10d is not None:
            ratio = float(row.volume) / float(row.avg_volume_10d)
            if ratio > VOLUME_RATIO_THRESHOLD:
                signals.append("volume_spike")

        if cm is not None and cm.bid_ask_spread is not None and cm.avg_bid_ask_spread_5d is not None:
            if float(cm.bid_ask_spread) < float(cm.avg_bid_ask_spread_5d) * SPREAD_NARROWING_FACTOR:
                signals.append("spread_narrowing")
        elif row.bid is not None and row.ask is not None and cm is not None and cm.avg_bid_ask_spread_5d is not None:
            # Fallback: compute current spread on the fly
            mid = (float(row.bid) + float(row.ask)) / 2.0
            if mid > 0:
                current_spread = (float(row.ask) - float(row.bid)) / mid * 100.0
                if current_spread < float(cm.avg_bid_ask_spread_5d) * SPREAD_NARROWING_FACTOR:
                    signals.append("spread_narrowing")

        if cm is not None and cm.sma_20 is not None:
            if float(row.last) > float(cm.sma_20):
                signals.append("above_sma20")

        confidence = _signals_to_confidence(signals)
        if confidence is None:
            continue

        volume_ratio = _volume_ratio(row.volume, row.avg_volume_10d)
        meta: dict = {
            "signals": signals,
            "change_pct": round(change_pct_f, 4),
            "raw_change_pct": round(raw_change_pct, 4),
            "volume_ratio": round(volume_ratio, 2) if volume_ratio else None,
            "last": float(row.last),
            "sma_20": float(cm.sma_20) if cm and cm.sma_20 else None,
            "bid_ask_spread": float(cm.bid_ask_spread) if cm and cm.bid_ask_spread else None,
            "avg_bid_ask_spread_5d": float(cm.avg_bid_ask_spread_5d) if cm and cm.avg_bid_ask_spread_5d else None,
        }
        if post_exdiv_buying:
            meta["ex_div_adjusted"] = True
            meta["ex_date"] = ex_date.isoformat() if ex_date else None
            meta["div_amount"] = round(div_pct * float(row.last) / 100.0, 4) if div_pct else None
            meta["div_pct"] = round(div_pct, 4)
            if "post_exdiv_buying" not in signals:
                signals.append("post_exdiv_buying")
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

    Fires when ≥2 of the following 4 signals are present:
      1. change_pct < -PRICE_MOVE_THRESHOLD_PCT  (price down)
      2. volume / avg_volume_10d > VOLUME_RATIO_THRESHOLD  (volume spike)
      3. current bid_ask_spread > avg_bid_ask_spread_5d * SPREAD_WIDENING_FACTOR  (widening)
      4. last < sma_20  (below 20-day moving average)

    Confidence: high if ≥3 signals, medium if exactly 2.
    """
    evaluate_active_selling._sorter_id = SORTER_ACTIVE_SELLING

    price_rows, metrics_by_sec, _, exdiv_by_sec = await _load_behavioral_data(session)
    matches: list[SorterMatch] = []

    for row in price_rows:
        if not _passes_liquidity_guard(row.avg_volume_10d):
            continue
        if row.change_pct is None or row.last is None:
            continue
        if float(row.change_pct) >= 0:
            continue  # must be a negative day

        last_f = float(row.last)
        raw_change_pct = float(row.change_pct)

        # Ex-dividend adjustment: the stock drops by the dividend on ex-div day.
        # Adjust back so we're measuring price move net of the dividend gap.
        exdiv_info = exdiv_by_sec.get(row.security_id)
        div_pct: float = 0.0
        ex_date_sell: date | None = None
        if exdiv_info is not None and last_f > 0:
            ex_date_sell, div_amount = exdiv_info
            div_pct = div_amount / last_f * 100.0

        adjusted_change_pct = raw_change_pct + div_pct

        # Suppress: if after adjustment the stock is actually flat or up, it's NOT selling.
        # The raw decline was just the ex-div gap — this is normal price behavior.
        if adjusted_change_pct >= -PRICE_MOVE_THRESHOLD_PCT:
            if ex_date_sell is not None:
                logger.debug(
                    "active_selling suppressed for %s: raw %.2f%% + div %.2f%% = adjusted %.2f%% (ex-div %s)",
                    row.symbol if hasattr(row, "symbol") else row.security_id,
                    raw_change_pct, div_pct, adjusted_change_pct, ex_date_sell,
                )
            continue

        signals: list[str] = []
        cm = metrics_by_sec.get(row.security_id)

        change_pct_f = adjusted_change_pct
        if change_pct_f < -PRICE_MOVE_THRESHOLD_PCT:
            signals.append("price_down")

        if row.volume is not None and row.avg_volume_10d is not None:
            ratio = float(row.volume) / float(row.avg_volume_10d)
            if ratio > VOLUME_RATIO_THRESHOLD:
                signals.append("volume_spike")

        if cm is not None and cm.bid_ask_spread is not None and cm.avg_bid_ask_spread_5d is not None:
            if float(cm.bid_ask_spread) > float(cm.avg_bid_ask_spread_5d) * SPREAD_WIDENING_FACTOR:
                signals.append("spread_widening")

        if cm is not None and cm.sma_20 is not None:
            if float(row.last) < float(cm.sma_20):
                signals.append("below_sma20")

        confidence = _signals_to_confidence(signals)
        if confidence is None:
            continue

        volume_ratio = _volume_ratio(row.volume, row.avg_volume_10d)
        meta: dict = {
            "signals": signals,
            "change_pct": round(change_pct_f, 4),
            "raw_change_pct": round(raw_change_pct, 4),
            "volume_ratio": round(volume_ratio, 2) if volume_ratio else None,
            "last": float(row.last),
            "sma_20": float(cm.sma_20) if cm and cm.sma_20 else None,
            "bid_ask_spread": float(cm.bid_ask_spread) if cm and cm.bid_ask_spread else None,
            "avg_bid_ask_spread_5d": float(cm.avg_bid_ask_spread_5d) if cm and cm.avg_bid_ask_spread_5d else None,
        }
        if ex_date_sell is not None:
            meta["ex_div_adjusted"] = True
            meta["ex_date"] = ex_date_sell.isoformat()
            meta["div_amount"] = round(div_pct * last_f / 100.0, 4)
            meta["div_pct"] = round(div_pct, 4)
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
    Range / Chop — price has been consolidating in a tight band.

    Fires when ALL of:
      - last 5 closes span ≤ RANGE_CHOP_MAX_BAND_PCT (2%)
      - RSI-14 is between 40 and 60 (neutral, no directional momentum)

    Confidence: always "low" (range_chop is a neutral/informational signal).
    """
    evaluate_range_chop._sorter_id = SORTER_RANGE_CHOP

    _, metrics_by_sec, history_by_sec, _ = await _load_behavioral_data(session)

    # Load live prices for last/volume guard
    price_stmt = (
        select(Security.id.label("security_id"), Price.avg_volume_10d)
        .join(Price, Price.security_id == Security.id)
        .where(Security.is_active.is_(True))
    )
    price_rows = {row.security_id: row for row in (await session.execute(price_stmt)).all()}

    matches: list[SorterMatch] = []

    for sec_id, history in history_by_sec.items():
        price_row = price_rows.get(sec_id)
        if price_row and not _passes_liquidity_guard(price_row.avg_volume_10d):
            continue

        closes = [float(c) for _, c in history if c is not None]
        if len(closes) < RANGE_CHOP_MIN_DAYS:
            continue

        last_5 = closes[-5:]
        high_5d = max(last_5)
        low_5d = min(last_5)
        if low_5d <= 0:
            continue

        range_pct = (high_5d - low_5d) / low_5d
        if range_pct >= RANGE_CHOP_MAX_BAND_PCT:
            continue

        cm = metrics_by_sec.get(sec_id)
        if cm is None or cm.rsi_14 is None:
            continue

        rsi = float(cm.rsi_14)
        if not (RANGE_CHOP_RSI_LOW <= rsi <= RANGE_CHOP_RSI_HIGH):
            continue

        matches.append(
            SorterMatch(
                security_id=sec_id,
                sorter_id=SORTER_RANGE_CHOP,
                sorter_family=SORTER_FAMILY,
                confidence="low",
                metadata={
                    "range_pct_5d": round(range_pct * 100, 4),
                    "high_5d": round(high_5d, 4),
                    "low_5d": round(low_5d, 4),
                    "rsi_14": round(rsi, 2),
                },
                expires_delta=timedelta(days=1),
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
         (more than 2σ from 20-day mean of daily returns)
      B. Price breaks 52-week high or low (last >= high_52w or last <= low_52w)

    Confidence:
      - high: 52w break
      - high: statistical outlier with |z-score| > 3
      - medium: statistical outlier with 2 ≤ |z-score| < 3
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

        # Check 52w break (using tight tolerance to avoid noise at 52w high/low proximity)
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

        # Statistical outlier check
        cm = metrics_by_sec.get(row.security_id)
        closes = history_by_sec.get(row.security_id, [])
        if len(closes) >= ABNORMAL_MIN_STDDEV_DAYS + 1:
            # Compute 20d mean and stddev from price_history returns
            returns = [(closes[i] / closes[i - 1] - 1.0) * 100.0 for i in range(1, len(closes)) if closes[i - 1] > 0]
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
            # Fallback: use stored stddev (no mean available, assume mean ≈ 0 for preferreds)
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
