"""
Technical indicator batch computation.

Phase 2: Computes RSI-14, SMA-20/200, bid-ask spread, 52w % position,
         change_pct_stddev_20d, and avg_bid_ask_spread_5d from price_history
         and live prices. Results are stored in calculated_metrics.

All pure math helpers take lists of floats and return Optional[float].
They have no DB or HTTP dependencies and are independently testable.
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.calculated_metric import CalculatedMetric
from models.price import Price
from models.price_history import PriceHistory
from models.security import Security


# ---------------------------------------------------------------------------
# Pure math helpers
# ---------------------------------------------------------------------------


def compute_sma(closes: list[float], period: int) -> Optional[float]:
    """Simple moving average of the last `period` values."""
    if len(closes) < period:
        return None
    window = closes[-period:]
    return round(sum(window) / period, 4)


def compute_rsi(closes: list[float], period: int = 14) -> Optional[float]:
    """
    Wilder's RSI using exponential smoothing (standard charting definition).

    Requires at least period+1 closes.
    Returns a value in [0, 100].
    """
    if len(closes) < period + 1:
        return None

    gains: list[float] = []
    losses: list[float] = []
    for i in range(1, len(closes)):
        delta = closes[i] - closes[i - 1]
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))

    # Seed with first `period` values
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    # Wilder smoothing over the rest
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period

    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 2)


def compute_stddev(values: list[float]) -> Optional[float]:
    """Population standard deviation of a list of floats."""
    n = len(values)
    if n < 2:
        return None
    mean = sum(values) / n
    variance = sum((v - mean) ** 2 for v in values) / n
    return round(math.sqrt(variance), 4)


def compute_daily_returns(closes: list[float]) -> list[float]:
    """Percentage returns: (close[i] / close[i-1] - 1) * 100."""
    returns = []
    for i in range(1, len(closes)):
        if closes[i - 1] > 0:
            returns.append((closes[i] / closes[i - 1] - 1.0) * 100.0)
    return returns


def compute_bid_ask_spread_pct(bid: Optional[float], ask: Optional[float]) -> Optional[float]:
    """
    Spread as a percentage of mid-price: (ask - bid) / mid * 100.
    Returns None if bid/ask are missing or mid is zero.
    """
    if bid is None or ask is None or bid <= 0 or ask <= 0:
        return None
    mid = (bid + ask) / 2.0
    if mid <= 0:
        return None
    return round((ask - bid) / mid * 100.0, 4)


def compute_hl_52w_pct(
    last: Optional[float],
    high_52w: Optional[float],
    low_52w: Optional[float],
) -> Optional[float]:
    """
    Position within the 52-week range: (last - low) / (high - low).
    Returns a value in [0, 1] where 1 = at 52w high, 0 = at 52w low.
    """
    if last is None or high_52w is None or low_52w is None:
        return None
    rng = high_52w - low_52w
    if rng <= 0:
        return None
    return round((last - low_52w) / rng, 4)


# ---------------------------------------------------------------------------
# Batch computation entry point
# ---------------------------------------------------------------------------


async def run_technical_metrics_batch(
    db: AsyncSession,
    symbols: list[str] | None = None,
    lookback_days: int = 210,
) -> dict[str, int]:
    """
    Compute technical indicators for all (or a subset of) securities and
    upsert results into calculated_metrics.

    Indicators computed:
      - rsi_14             (from price_history, last 15+ closes)
      - sma_20             (from price_history, last 20 closes)
      - sma_200            (from price_history, last 200 closes)
      - bid_ask_spread     (from prices.bid / prices.ask)
      - hl_52w_pct         (from prices.last, high_52w, low_52w)
      - change_pct_stddev_20d  (from price_history, last 21 closes → 20 returns)
      - avg_bid_ask_spread_5d  (from price_history.bid/ask, last 5 days with data)

    Returns {"updated": N, "created": N, "skipped": N}.
    """
    cutoff = date.today() - timedelta(days=lookback_days)

    # --- Load live prices ---
    price_stmt = select(
        Price.security_id,
        Price.last,
        Price.bid,
        Price.ask,
        Price.high_52w,
        Price.low_52w,
    )
    if symbols:
        # Join via securities to filter by symbol
        price_stmt = (
            select(
                Price.security_id,
                Price.last,
                Price.bid,
                Price.ask,
                Price.high_52w,
                Price.low_52w,
            )
            .join(Security, Security.id == Price.security_id)
            .where(Security.symbol.in_(symbols))
        )
    live_prices = {
        row.security_id: row
        for row in (await db.execute(price_stmt)).all()
    }

    # --- Load price history (close + bid/ask, sorted oldest→newest) ---
    ph_stmt = (
        select(
            PriceHistory.security_id,
            PriceHistory.price_date,
            PriceHistory.close,
            PriceHistory.bid,
            PriceHistory.ask,
        )
        .where(PriceHistory.price_date >= cutoff)
        .order_by(PriceHistory.security_id.asc(), PriceHistory.price_date.asc())
    )
    if symbols:
        ph_stmt = (
            select(
                PriceHistory.security_id,
                PriceHistory.price_date,
                PriceHistory.close,
                PriceHistory.bid,
                PriceHistory.ask,
            )
            .join(Security, Security.id == PriceHistory.security_id)
            .where(
                Security.symbol.in_(symbols),
                PriceHistory.price_date >= cutoff,
            )
            .order_by(PriceHistory.security_id.asc(), PriceHistory.price_date.asc())
        )

    history_by_sec: dict[int, list[tuple[date, float | None, float | None, float | None]]] = (
        defaultdict(list)
    )
    for row in (await db.execute(ph_stmt)).all():
        history_by_sec[row.security_id].append(
            (row.price_date, row.close, row.bid, row.ask)
        )

    # --- Determine security_ids to process ---
    sec_ids = set(live_prices.keys()) | set(history_by_sec.keys())

    # --- Load existing calculated_metrics rows ---
    existing_stmt = select(CalculatedMetric).where(
        CalculatedMetric.security_id.in_(sec_ids)
    )
    existing_rows = {
        cm.security_id: cm
        for cm in (await db.execute(existing_stmt)).scalars().all()
    }

    updated = 0
    created = 0
    skipped = 0

    for sec_id in sec_ids:
        price_row = live_prices.get(sec_id)
        history = history_by_sec.get(sec_id, [])

        # Extract closes (non-null only)
        closes = [float(c) for _, c, _, _ in history if c is not None]

        # RSI-14
        rsi = compute_rsi(closes, period=14)

        # SMA-20 and SMA-200
        sma20 = compute_sma(closes, period=20)
        sma200 = compute_sma(closes, period=200)

        # change_pct_stddev_20d: stddev of last 20 daily returns
        returns_20 = compute_daily_returns(closes[-21:]) if len(closes) >= 21 else []
        stddev_20d = compute_stddev(returns_20) if len(returns_20) >= 5 else None

        # bid_ask_spread from live prices
        bid = float(price_row.bid) if price_row and price_row.bid is not None else None
        ask = float(price_row.ask) if price_row and price_row.ask is not None else None
        bid_ask = compute_bid_ask_spread_pct(bid, ask)

        # avg_bid_ask_spread_5d from price_history bid/ask (last 5 rows with both values)
        hist_spreads = []
        for _, _, h_bid, h_ask in reversed(history):
            if h_bid is not None and h_ask is not None:
                spread = compute_bid_ask_spread_pct(float(h_bid), float(h_ask))
                if spread is not None:
                    hist_spreads.append(spread)
            if len(hist_spreads) >= 5:
                break
        # Fall back to current bid/ask if no history
        if not hist_spreads and bid_ask is not None:
            hist_spreads = [bid_ask]
        avg_spread_5d = round(sum(hist_spreads) / len(hist_spreads), 4) if hist_spreads else None

        # hl_52w_pct from live price
        last_price = float(price_row.last) if price_row and price_row.last is not None else None
        high52 = float(price_row.high_52w) if price_row and price_row.high_52w is not None else None
        low52 = float(price_row.low_52w) if price_row and price_row.low_52w is not None else None
        hl_pct = compute_hl_52w_pct(last_price, high52, low52)

        has_anything = any(
            v is not None
            for v in (rsi, sma20, sma200, bid_ask, hl_pct, stddev_20d, avg_spread_5d)
        )
        if not has_anything:
            skipped += 1
            continue

        cm = existing_rows.get(sec_id)
        if cm is not None:
            if rsi is not None:
                cm.rsi_14 = rsi
            if sma20 is not None:
                cm.sma_20 = sma20
            if sma200 is not None:
                cm.sma_200 = sma200
            if bid_ask is not None:
                cm.bid_ask_spread = bid_ask
            if hl_pct is not None:
                cm.hl_52w_pct = hl_pct
            if stddev_20d is not None:
                cm.change_pct_stddev_20d = stddev_20d
            if avg_spread_5d is not None:
                cm.avg_bid_ask_spread_5d = avg_spread_5d
            updated += 1
        else:
            db.add(
                CalculatedMetric(
                    security_id=sec_id,
                    rsi_14=rsi,
                    sma_20=sma20,
                    sma_200=sma200,
                    bid_ask_spread=bid_ask,
                    hl_52w_pct=hl_pct,
                    change_pct_stddev_20d=stddev_20d,
                    avg_bid_ask_spread_5d=avg_spread_5d,
                )
            )
            created += 1

    return {"updated": updated, "created": created, "skipped": skipped}
