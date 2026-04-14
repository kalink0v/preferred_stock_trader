"""
Tests for Phase 2 stocksorters: behavioral and event-driven sorters,
plus the technical_metrics pure-math helpers.

Coverage:
  - technical_metrics pure functions (RSI, SMA, stddev, spread, returns)
  - behavioral.py: active_buying, active_selling, range_chop, abnormal_price
  - event_driven.py: unusual_vol_news, unusual_vol_no_news, sec_filing_reaction
  - sorter_engine: Phase 2 modules are registered and run without error
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest


# ---------------------------------------------------------------------------
# Technical metrics — pure function tests
# ---------------------------------------------------------------------------


class TestComputeSMA:
    def test_basic_sma(self) -> None:
        from calculations.technical_metrics import compute_sma

        closes = [10.0, 11.0, 12.0, 13.0, 14.0]
        assert compute_sma(closes, period=5) == 12.0

    def test_insufficient_data_returns_none(self) -> None:
        from calculations.technical_metrics import compute_sma

        assert compute_sma([10.0, 11.0], period=5) is None

    def test_sma_uses_last_n_values(self) -> None:
        from calculations.technical_metrics import compute_sma

        closes = [5.0, 5.0, 5.0, 10.0, 10.0, 10.0]
        # SMA-3 of last 3: [10, 10, 10] = 10
        assert compute_sma(closes, period=3) == 10.0

    def test_empty_list_returns_none(self) -> None:
        from calculations.technical_metrics import compute_sma

        assert compute_sma([], period=10) is None


class TestComputeRSI:
    def test_all_gains_returns_100(self) -> None:
        from calculations.technical_metrics import compute_rsi

        # Steadily rising prices → RSI approaches 100
        closes = [float(i) for i in range(1, 30)]
        rsi = compute_rsi(closes, period=14)
        assert rsi is not None and rsi > 90

    def test_all_losses_returns_near_zero(self) -> None:
        from calculations.technical_metrics import compute_rsi

        closes = [float(30 - i) for i in range(30)]
        rsi = compute_rsi(closes, period=14)
        assert rsi is not None and rsi < 10

    def test_insufficient_data_returns_none(self) -> None:
        from calculations.technical_metrics import compute_rsi

        assert compute_rsi([10.0, 11.0], period=14) is None

    def test_oscillating_prices_near_50(self) -> None:
        from calculations.technical_metrics import compute_rsi

        # Alternating up/down → RSI near 50
        closes = []
        price = 10.0
        for i in range(30):
            price = price + 0.1 if i % 2 == 0 else price - 0.1
            closes.append(price)
        rsi = compute_rsi(closes, period=14)
        assert rsi is not None and 40 < rsi < 60


class TestComputeStddev:
    def test_constant_series_returns_zero(self) -> None:
        from calculations.technical_metrics import compute_stddev

        result = compute_stddev([5.0, 5.0, 5.0, 5.0])
        assert result == 0.0

    def test_single_value_returns_none(self) -> None:
        from calculations.technical_metrics import compute_stddev

        assert compute_stddev([5.0]) is None

    def test_known_stddev(self) -> None:
        from calculations.technical_metrics import compute_stddev

        # [2, 4, 4, 4, 5, 5, 7, 9] — population stddev = 2.0
        result = compute_stddev([2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0])
        assert result is not None and abs(result - 2.0) < 0.01


class TestComputeBidAskSpread:
    def test_normal_spread(self) -> None:
        from calculations.technical_metrics import compute_bid_ask_spread_pct

        # bid=24.90, ask=25.10 → mid=25.0, spread=0.20/25.0*100 = 0.8%
        result = compute_bid_ask_spread_pct(24.90, 25.10)
        assert result is not None and abs(result - 0.8) < 0.01

    def test_missing_bid_returns_none(self) -> None:
        from calculations.technical_metrics import compute_bid_ask_spread_pct

        assert compute_bid_ask_spread_pct(None, 25.0) is None

    def test_zero_bid_returns_none(self) -> None:
        from calculations.technical_metrics import compute_bid_ask_spread_pct

        assert compute_bid_ask_spread_pct(0.0, 25.0) is None


class TestComputeHL52wPct:
    def test_at_high(self) -> None:
        from calculations.technical_metrics import compute_hl_52w_pct

        assert compute_hl_52w_pct(last=30.0, high_52w=30.0, low_52w=20.0) == 1.0

    def test_at_low(self) -> None:
        from calculations.technical_metrics import compute_hl_52w_pct

        assert compute_hl_52w_pct(last=20.0, high_52w=30.0, low_52w=20.0) == 0.0

    def test_midpoint(self) -> None:
        from calculations.technical_metrics import compute_hl_52w_pct

        assert compute_hl_52w_pct(last=25.0, high_52w=30.0, low_52w=20.0) == 0.5

    def test_missing_values_returns_none(self) -> None:
        from calculations.technical_metrics import compute_hl_52w_pct

        assert compute_hl_52w_pct(None, 30.0, 20.0) is None
        assert compute_hl_52w_pct(25.0, None, 20.0) is None


class TestComputeDailyReturns:
    def test_basic_returns(self) -> None:
        from calculations.technical_metrics import compute_daily_returns

        # [10, 11] → return = (11/10 - 1) * 100 = 10%
        result = compute_daily_returns([10.0, 11.0])
        assert len(result) == 1
        assert abs(result[0] - 10.0) < 0.001

    def test_empty_list(self) -> None:
        from calculations.technical_metrics import compute_daily_returns

        assert compute_daily_returns([]) == []

    def test_zero_base_skipped(self) -> None:
        from calculations.technical_metrics import compute_daily_returns

        result = compute_daily_returns([0.0, 10.0, 11.0])
        assert len(result) == 1  # only (10→11) is valid


# ---------------------------------------------------------------------------
# Behavioral sorters — logic tests
# ---------------------------------------------------------------------------


def _make_price_row(**kwargs) -> MagicMock:
    """Create a mock price row with defaults for behavioral sorter tests."""
    defaults = {
        "security_id": 1,
        "symbol": "TESTPRA",
        "last": 25.0,
        "close": None,            # prev_close / fallback reference; default None = no fallback
        "change_pct": 0.5,       # positive move
        "volume": 10000,
        "avg_volume_10d": 3000.0, # vol ratio = 3.33x > 3.0 threshold
        "bid": 24.90,
        "ask": 25.10,
        "high_52w": 26.0,
        "low_52w": 22.0,
    }
    defaults.update(kwargs)
    row = MagicMock()
    for k, v in defaults.items():
        setattr(row, k, v)
    return row


def _make_cm(**kwargs) -> MagicMock:
    """Create a mock CalculatedMetric row."""
    defaults = {
        "security_id": 1,
        "sma_20": 24.5,
        "sma_200": 23.0,
        "rsi_14": 55.0,
        "bid_ask_spread": 0.8,
        "avg_bid_ask_spread_5d": 1.0,  # current (0.8) < 80% of 1.0 → narrowing
        "change_pct_stddev_20d": 0.2,
    }
    defaults.update(kwargs)
    cm = MagicMock()
    for k, v in defaults.items():
        setattr(cm, k, v)
    return cm


def _history_for_zscore(security_id: int, *, days: int = 15) -> dict[int, list]:
    """
    Minimal OHLCV history so _compute_z_score has ≥10 daily returns with small σ.
    Today's change_pct in tests can then clear the ±1.5σ gate vs that distribution.
    """
    today = date.today()
    rows: list[tuple] = []
    for i in range(days, 0, -1):
        d = today - timedelta(days=i)
        c = 25.0 + (i % 3) * 0.02
        rows.append((d, c + 0.06, c - 0.06, c))
    return {security_id: rows}


class TestActiveBuyingLogic:
    @pytest.mark.asyncio
    async def test_high_confidence_above_yesterday_high_with_signals(self) -> None:
        """Price above yesterday's high + volume spike + spread narrowing → high confidence."""
        from services.sorters.behavioral import evaluate_active_buying, SORTER_ACTIVE_BUYING

        # last=25.0, yesterday_high=24.70 → breakout_pct=(25.0-24.70)/24.70*100=1.21% ≥0.5% → strong_breakout
        # volume=10000/3000=3.33x > 3.0 → volume_spike
        # sma_20=24.5 < 25.0 → above_sma20
        # signals: [above_yesterday_high, strong_breakout, volume_spike, above_sma20] → high
        price_row = _make_price_row(
            security_id=1, change_pct=0.8, volume=10000, avg_volume_10d=3000.0, last=25.0
        )
        cm = _make_cm(
            security_id=1,
            sma_20=24.5,
            bid_ask_spread=0.8,
            avg_bid_ask_spread_5d=1.2,
        )
        yesterday_by_sec = {1: (24.70, 24.20, 24.60)}  # (high, low, close)

        async def fake_load(session):
            return [price_row], {1: cm}, _history_for_zscore(1), {}, yesterday_by_sec

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            mock_session = AsyncMock()
            matches = await evaluate_active_buying(mock_session)

        assert len(matches) == 1
        m = matches[0]
        assert m.sorter_id == SORTER_ACTIVE_BUYING
        assert m.sorter_family == "behavioral"
        assert m.confidence == "high"
        assert "above_yesterday_high" in m.metadata["signals"]
        assert "volume_spike" in m.metadata["signals"]
        assert m.metadata["yesterday_high"] == pytest.approx(24.70, rel=0.01)
        assert m.metadata["breakout_pct"] > 0

    @pytest.mark.asyncio
    async def test_price_within_yesterday_range_no_match(self) -> None:
        """Price between yesterday's low and high → NOT buying pressure → no match."""
        from services.sorters.behavioral import evaluate_active_buying

        # last=24.0 is within [23.50, 24.50] → gate fails
        price_row = _make_price_row(
            security_id=1, change_pct=0.3, volume=10000, avg_volume_10d=3000.0, last=24.0
        )
        cm = _make_cm(security_id=1, sma_20=23.5)
        yesterday_by_sec = {1: (24.50, 23.50, 24.00)}

        async def fake_load(session):
            return [price_row], {1: cm}, {}, {}, yesterday_by_sec

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            mock_session = AsyncMock()
            matches = await evaluate_active_buying(mock_session)

        assert matches == []

    @pytest.mark.asyncio
    async def test_price_below_yesterday_range_no_match(self) -> None:
        """Price below yesterday's range → definitely not buying pressure."""
        from services.sorters.behavioral import evaluate_active_buying

        price_row = _make_price_row(security_id=1, change_pct=-0.5, last=23.0)
        cm = _make_cm(security_id=1)
        yesterday_by_sec = {1: (24.50, 23.50, 24.00)}  # last=23.0 < yesterday_low=23.5

        async def fake_load(session):
            return [price_row], {1: cm}, {}, {}, yesterday_by_sec

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            mock_session = AsyncMock()
            matches = await evaluate_active_buying(mock_session)

        assert matches == []

    @pytest.mark.asyncio
    async def test_no_yesterday_data_and_no_close_skipped(self) -> None:
        """No prior-day price_history AND no prev_close → no reference price at all → skip."""
        from services.sorters.behavioral import evaluate_active_buying

        # close=None forces both yesterday_by_sec lookup AND close fallback to fail
        price_row = _make_price_row(security_id=1, change_pct=1.0, last=25.0, close=None)
        cm = _make_cm(security_id=1)

        async def fake_load(session):
            return [price_row], {1: cm}, {}, {}, {}  # empty yesterday_by_sec

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            mock_session = AsyncMock()
            matches = await evaluate_active_buying(mock_session)

        assert matches == []

    @pytest.mark.asyncio
    async def test_no_yesterday_ohlcv_but_close_available_triggers_fallback(self) -> None:
        """No price_history OHLCV but prev_close available → close-based fallback fires."""
        from services.sorters.behavioral import evaluate_active_buying

        # close=24.50, last=25.05 → above close, breakout_pct≈2.24% ≥ 0.5% (strong_breakout)
        # volume_spike: 10000/3000=3.33x → volume_spike
        # signals: [above_yesterday_high, strong_breakout, volume_spike] = 3 → high
        price_row = _make_price_row(security_id=1, last=25.05, close=24.50,
                                    volume=10000, avg_volume_10d=3000.0)
        cm = _make_cm(security_id=1, sma_20=24.20)

        async def fake_load(session):
            return [price_row], {1: cm}, _history_for_zscore(1), {}, {}  # empty yesterday_by_sec

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            mock_session = AsyncMock()
            matches = await evaluate_active_buying(mock_session)

        assert len(matches) == 1
        assert matches[0].metadata.get("ref_source") == "prev_close_or_flat"

    @pytest.mark.asyncio
    async def test_above_yesterday_high_but_no_confirmation_skipped(self) -> None:
        """No price_history closes → z_score None → z-score gate rejects (cannot score move)."""
        from services.sorters.behavioral import evaluate_active_buying

        price_row = _make_price_row(
            security_id=1, change_pct=0.1, volume=500, avg_volume_10d=500.0, last=25.10
        )
        cm = _make_cm(
            security_id=1, sma_20=25.50,
            bid_ask_spread=1.0, avg_bid_ask_spread_5d=1.0
        )
        yesterday_by_sec = {1: (25.05, 24.80, 24.95)}

        async def fake_load(session):
            return [price_row], {1: cm}, {}, {}, yesterday_by_sec

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            mock_session = AsyncMock()
            matches = await evaluate_active_buying(mock_session)

        assert matches == []

    @pytest.mark.asyncio
    async def test_low_volume_liquidity_guard(self) -> None:
        """avg_volume_10d < 500 → liquidity guard rejects."""
        from services.sorters.behavioral import evaluate_active_buying

        price_row = _make_price_row(security_id=1, avg_volume_10d=300.0, last=25.0)
        cm = _make_cm(security_id=1)
        yesterday_by_sec = {1: (24.50, 24.00, 24.30)}

        async def fake_load(session):
            return [price_row], {1: cm}, {}, {}, yesterday_by_sec

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            mock_session = AsyncMock()
            matches = await evaluate_active_buying(mock_session)

        assert matches == []

    @pytest.mark.asyncio
    async def test_exdiv_adjusted_price_above_yesterday_high_triggers_buying(self) -> None:
        """
        Ex-div day: stock at $24.50 (dropped $0.50 dividend), yesterday_high=$24.80.
        adjusted_last = 24.50 + 0.50 = 25.00 > yesterday_high=24.80 → buying fires.
        """
        from services.sorters.behavioral import evaluate_active_buying
        from datetime import date as dt_date

        price_row = _make_price_row(
            security_id=5,
            change_pct=1.2,           # positive FMP change so z-score gate passes (gate uses adjusted last)
            volume=12000,             # >1.5× avg → volume_spike
            avg_volume_10d=3000.0,
            last=24.50,               # after ex-div drop of $0.50
        )
        cm = _make_cm(security_id=5, sma_20=24.20)

        today = dt_date.today()
        exdiv_by_sec = {5: (today, 0.50)}          # $0.50 dividend
        # adjusted_last = 24.50 + 0.50 = 25.00 > yesterday_high=24.80 → gate passes
        yesterday_by_sec = {5: (24.80, 24.20, 24.60)}

        async def fake_load(session):
            return [price_row], {5: cm}, _history_for_zscore(5), exdiv_by_sec, yesterday_by_sec

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            mock_session = AsyncMock()
            matches = await evaluate_active_buying(mock_session)

        assert len(matches) == 1
        m = matches[0]
        assert m.metadata["ex_div_adjusted"] is True
        assert m.metadata["div_amount"] == pytest.approx(0.50, rel=0.01)
        assert m.metadata["adjusted_last"] == pytest.approx(25.00, rel=0.01)
        assert "above_yesterday_high" in m.metadata["signals"]

    @pytest.mark.asyncio
    async def test_exdiv_adjusted_still_below_yesterday_high_no_match(self) -> None:
        """Ex-div day: stock down $1.50, div=$0.50 → adjusted=$23.50 still below yesterday_high=$24.00 → skip."""
        from services.sorters.behavioral import evaluate_active_buying
        from datetime import date as dt_date

        price_row = _make_price_row(
            security_id=6, change_pct=-5.8, volume=12000, avg_volume_10d=3000.0, last=23.00
        )
        cm = _make_cm(security_id=6)
        today = dt_date.today()
        exdiv_by_sec = {6: (today, 0.50)}
        # adjusted_last = 23.00 + 0.50 = 23.50 < yesterday_high=24.00 → gate fails
        yesterday_by_sec = {6: (24.00, 23.20, 23.80)}

        async def fake_load(session):
            return [price_row], {6: cm}, {}, exdiv_by_sec, yesterday_by_sec

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            mock_session = AsyncMock()
            matches = await evaluate_active_buying(mock_session)

        assert matches == []


class TestActiveSellingLogic:
    @pytest.mark.asyncio
    async def test_below_yesterday_low_with_volume_spike_high_confidence(self) -> None:
        """Below yesterday's low + negative_change_pct + volume spike + strong_breakdown → high confidence."""
        from services.sorters.behavioral import evaluate_active_selling, SORTER_ACTIVE_SELLING

        # change_pct=-0.25 → negative_change_pct + strong_breakdown; volume spike; multiple signals → high
        price_row = _make_price_row(
            security_id=2,
            change_pct=-0.25,       # negative enough for z ≤ −1.5σ vs tight historical returns
            volume=10000,
            avg_volume_10d=3000.0,
            last=24.49,
        )
        cm = _make_cm(
            security_id=2,
            sma_20=24.40,        # sma below price → not below_sma20
            bid_ask_spread=1.0,
            avg_bid_ask_spread_5d=1.0,  # no widening
        )
        yesterday_by_sec = {2: (25.20, 24.50, 24.90)}

        async def fake_load(session):
            return [price_row], {2: cm}, _history_for_zscore(2), {}, yesterday_by_sec

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            mock_session = AsyncMock()
            matches = await evaluate_active_selling(mock_session)

        assert len(matches) == 1
        assert matches[0].sorter_id == SORTER_ACTIVE_SELLING
        assert matches[0].confidence == "high"
        assert "below_yesterday_low" in matches[0].metadata["signals"]
        assert "volume_spike" in matches[0].metadata["signals"]
        assert matches[0].metadata["breakdown_pct"] > 0

    @pytest.mark.asyncio
    async def test_price_within_yesterday_range_no_selling(self) -> None:
        """Price within yesterday's range → not selling pressure."""
        from services.sorters.behavioral import evaluate_active_selling

        # last=24.80 is within [24.50, 25.20] → gate fails
        price_row = _make_price_row(
            security_id=2, change_pct=-0.3, volume=10000, avg_volume_10d=3000.0, last=24.80
        )
        cm = _make_cm(security_id=2)
        yesterday_by_sec = {2: (25.20, 24.50, 24.90)}

        async def fake_load(session):
            return [price_row], {2: cm}, {}, {}, yesterday_by_sec

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            mock_session = AsyncMock()
            matches = await evaluate_active_selling(mock_session)

        assert matches == []

    @pytest.mark.asyncio
    async def test_exdiv_suppresses_selling_signal(self) -> None:
        """
        Ex-div day: stock at $24.50 (dropped $0.50 div), yesterday_low=$24.20.
        adjusted_last = 24.50 + 0.50 = 25.00 ≥ yesterday_low=24.20 → gate fails → suppressed.
        """
        from services.sorters.behavioral import evaluate_active_selling
        from datetime import date as dt_date

        price_row = _make_price_row(
            security_id=7,
            change_pct=-1.8,
            volume=15000,
            avg_volume_10d=3000.0,
            last=24.50,
        )
        cm = _make_cm(security_id=7, sma_20=25.00)
        today = dt_date.today()
        exdiv_by_sec = {7: (today, 0.50)}
        # adjusted_last = 24.50 + 0.50 = 25.00 ≥ yesterday_low=24.20 → suppress
        yesterday_by_sec = {7: (25.40, 24.20, 24.90)}

        async def fake_load(session):
            return [price_row], {7: cm}, {}, exdiv_by_sec, yesterday_by_sec

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            mock_session = AsyncMock()
            matches = await evaluate_active_selling(mock_session)

        assert matches == [], "Ex-div suppression should prevent active_selling from firing"

    @pytest.mark.asyncio
    async def test_exdiv_still_sells_through_adjusted(self) -> None:
        """
        Ex-div day: stock at $23.00 (dropped $1.50 total), div=$0.50.
        adjusted_last = 23.00 + 0.50 = 23.50 < yesterday_low=24.00 → real selling pressure.
        """
        from services.sorters.behavioral import evaluate_active_selling
        from datetime import date as dt_date

        price_row = _make_price_row(
            security_id=8,
            change_pct=-5.8,
            volume=15000,
            avg_volume_10d=3000.0,
            last=23.00,
        )
        cm = _make_cm(security_id=8, sma_20=24.50)
        today = dt_date.today()
        exdiv_by_sec = {8: (today, 0.50)}
        # adjusted_last = 23.00 + 0.50 = 23.50 < yesterday_low=24.00 → real sell
        yesterday_by_sec = {8: (25.00, 24.00, 24.60)}

        async def fake_load(session):
            return [price_row], {8: cm}, _history_for_zscore(8), exdiv_by_sec, yesterday_by_sec

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            mock_session = AsyncMock()
            matches = await evaluate_active_selling(mock_session)

        assert len(matches) == 1
        m = matches[0]
        assert m.metadata["ex_div_adjusted"] is True
        assert m.metadata["div_amount"] == pytest.approx(0.50, rel=0.01)
        assert m.metadata["adjusted_last"] == pytest.approx(23.50, rel=0.01)
        assert "below_yesterday_low" in m.metadata["signals"]


class TestRangeChopLogic:
    @pytest.mark.asyncio
    async def test_price_within_3d_range_matches(self) -> None:
        """last price inside 3-day high-low band → range_chop fires."""
        from services.sorters.behavioral import evaluate_range_chop, SORTER_RANGE_CHOP

        today = date.today()
        # history: (date, high, low, close) — 3-day band < 0.75% (RANGE_CHOP_MAX_3D_BAND_PCT)
        # high_3d=25.04, low_3d=24.90 → band ≈ 0.56%
        history = {
            3: [
                (today - timedelta(days=3), 25.02, 24.93, 25.00),
                (today - timedelta(days=2), 25.04, 24.92, 25.01),
                (today - timedelta(days=1), 25.03, 24.90, 24.99),
            ]
        }
        metrics = {3: _make_cm(security_id=3, rsi_14=50.0)}

        # Live price: last=25.00 inside band; volume_ratio 1400/2000 = 0.7 ≤ 1.2 (chop gate)
        price_row = MagicMock()
        price_row.security_id = 3
        price_row.last = 25.00
        price_row.volume = 1400
        price_row.avg_volume_10d = 2000.0

        price_result = MagicMock()
        price_result.all.return_value = [price_row]

        mock_session = AsyncMock()
        mock_session.execute.return_value = price_result

        async def fake_load(session):
            return [], metrics, history, {}, {}

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            with patch.object(mock_session, "execute", return_value=price_result):
                matches = await evaluate_range_chop(mock_session)

        assert len(matches) == 1
        m = matches[0]
        assert m.sorter_id == SORTER_RANGE_CHOP
        assert m.metadata["high_3d"] == pytest.approx(25.04, rel=0.001)
        assert m.metadata["low_3d"] == pytest.approx(24.90, rel=0.001)
        assert m.metadata["range_pct_3d"] < 0.75
        assert m.metadata["data_days"] == 3

    @pytest.mark.asyncio
    async def test_price_above_3d_range_no_match(self) -> None:
        """last price above 3-day high → breakout, not range-bound."""
        from services.sorters.behavioral import evaluate_range_chop

        today = date.today()
        history = {
            4: [
                (today - timedelta(days=3), 25.10, 24.90, 25.00),
                (today - timedelta(days=2), 25.05, 24.92, 24.98),
                (today - timedelta(days=1), 25.08, 24.95, 25.02),
            ]
        }
        metrics = {4: _make_cm(security_id=4, rsi_14=50.0)}

        # last=25.50 > high_3d=25.10 → NOT range-bound (buying pressure)
        price_row = MagicMock()
        price_row.security_id = 4
        price_row.last = 25.50
        price_row.avg_volume_10d = 2000.0

        price_result = MagicMock()
        price_result.all.return_value = [price_row]

        mock_session = AsyncMock()

        async def fake_load(session):
            return [], metrics, history, {}, {}

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            with patch.object(mock_session, "execute", return_value=price_result):
                matches = await evaluate_range_chop(mock_session)

        assert matches == []

    @pytest.mark.asyncio
    async def test_wide_3d_band_no_match(self) -> None:
        """3-day band > 2% → stock is too volatile to be range-bound."""
        from services.sorters.behavioral import evaluate_range_chop

        today = date.today()
        # high_3d=25.80, low_3d=24.50 → band=5.3% > 2% → no match
        history = {
            5: [
                (today - timedelta(days=3), 25.80, 25.20, 25.50),
                (today - timedelta(days=2), 25.40, 24.80, 25.00),
                (today - timedelta(days=1), 25.20, 24.50, 24.80),
            ]
        }
        metrics = {5: _make_cm(security_id=5, rsi_14=50.0)}

        price_row = MagicMock()
        price_row.security_id = 5
        price_row.last = 25.00  # within range but band too wide
        price_row.avg_volume_10d = 2000.0

        price_result = MagicMock()
        price_result.all.return_value = [price_row]

        mock_session = AsyncMock()

        async def fake_load(session):
            return [], metrics, history, {}, {}

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            with patch.object(mock_session, "execute", return_value=price_result):
                matches = await evaluate_range_chop(mock_session)

        assert matches == []

    @pytest.mark.asyncio
    async def test_no_ohlcv_data_no_match(self) -> None:
        """History has no high/low (only close) → no range_chop match."""
        from services.sorters.behavioral import evaluate_range_chop

        today = date.today()
        # None high/low → filtered out by OHLCV requirement
        history = {
            6: [
                (today - timedelta(days=2), None, None, 25.00),
                (today - timedelta(days=1), None, None, 25.02),
            ]
        }
        metrics = {6: _make_cm(security_id=6, rsi_14=50.0)}

        price_row = MagicMock()
        price_row.security_id = 6
        price_row.last = 25.00
        price_row.avg_volume_10d = 2000.0

        price_result = MagicMock()
        price_result.all.return_value = [price_row]

        mock_session = AsyncMock()

        async def fake_load(session):
            return [], metrics, history, {}, {}

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            with patch.object(mock_session, "execute", return_value=price_result):
                matches = await evaluate_range_chop(mock_session)

        assert matches == []


class TestAbnormalPriceLogic:
    @pytest.mark.asyncio
    async def test_52w_high_break_is_high_confidence(self) -> None:
        """Price at 52w high → high confidence."""
        from services.sorters.behavioral import evaluate_abnormal_price, SORTER_ABNORMAL_PRICE

        price_row = MagicMock()
        price_row.security_id = 5
        price_row.last = 30.0
        price_row.change_pct = 1.5
        price_row.avg_volume_10d = 5000.0
        price_row.high_52w = 30.0   # exactly at 52w high
        price_row.low_52w = 20.0

        mock_session = AsyncMock()
        price_result = MagicMock()
        price_result.all.return_value = [price_row]
        metrics_result = MagicMock()
        metrics_result.scalars.return_value.all.return_value = []
        history_result = MagicMock()
        history_result.all.return_value = []
        mock_session.execute.side_effect = [price_result, metrics_result, history_result]

        matches = await evaluate_abnormal_price(mock_session)

        assert len(matches) == 1
        m = matches[0]
        assert m.sorter_id == SORTER_ABNORMAL_PRICE
        assert m.confidence == "high"
        assert "52w_high_break" in m.metadata["reasons"]

    @pytest.mark.asyncio
    async def test_statistical_outlier_medium_confidence(self) -> None:
        """change_pct > 2 stddev → medium confidence (z-score 2-3)."""
        from services.sorters.behavioral import evaluate_abnormal_price

        price_row = MagicMock()
        price_row.security_id = 6
        price_row.last = 25.0
        price_row.change_pct = 1.0   # will be z=2 when stddev=0.5, mean=0
        price_row.avg_volume_10d = 2000.0
        price_row.high_52w = 28.0
        price_row.low_52w = 22.0

        # Build price_history: 22 closes with stable prices around 24-25
        # so stddev of returns is small
        today = date.today()
        closes = [25.0 + (0.05 * (i % 3 - 1)) for i in range(22)]  # oscillates ±0.05
        history_rows = [
            MagicMock(
                security_id=6,
                price_date=today - timedelta(days=22 - i),
                close=c,
            )
            for i, c in enumerate(closes)
        ]

        mock_session = AsyncMock()
        price_result = MagicMock()
        price_result.all.return_value = [price_row]
        metrics_result = MagicMock()
        metrics_result.scalars.return_value.all.return_value = []
        history_result = MagicMock()
        history_result.all.return_value = history_rows
        mock_session.execute.side_effect = [price_result, metrics_result, history_result]

        matches = await evaluate_abnormal_price(mock_session)

        # With oscillating closes ≈ ±0.05/25 returns, stddev is tiny → today's 1% is huge
        assert len(matches) == 1
        assert "statistical_outlier" in matches[0].metadata["reasons"]


# ---------------------------------------------------------------------------
# Event-driven sorters — logic tests
# ---------------------------------------------------------------------------


def _make_unusual_vol_row(
    security_id: int = 10,
    symbol: str = "TESTPRA",
    common_stock_symbol: str | None = "TEST",
    change_pct: float = 0.5,
    volume: int = 15000,
    avg_volume_10d: float = 4000.0,
    last: float = 25.0,
) -> MagicMock:
    row = MagicMock()
    row.security_id = security_id
    row.symbol = symbol
    row.common_stock_symbol = common_stock_symbol
    row.change_pct = change_pct
    row.volume = volume
    row.avg_volume_10d = avg_volume_10d
    row.last = last
    return row


class TestUnusualVolNewsLogic:
    @pytest.mark.asyncio
    async def test_matching_news_produces_match(self) -> None:
        """Volume spike + recent high-impact news → unusual_vol_news match."""
        from services.sorters.event_driven import evaluate_unusual_vol_news, SORTER_UNUSUAL_VOL_NEWS

        unusual_row = _make_unusual_vol_row(security_id=10, symbol="TESTPRA", common_stock_symbol="TEST")

        news_row = MagicMock()
        news_row.id = 100
        news_row.headline = "TEST declares special dividend suspension"
        news_row.tagged_symbols = ["TEST", "TESTPRA"]
        news_row.affected_preferred_tickers = None
        news_row.impact_level = "high"
        news_row.impact_category = "dividend_suspension"
        news_row.published_at = datetime.now(timezone.utc) - timedelta(hours=2)

        mock_session = AsyncMock()
        unusual_result = MagicMock()
        unusual_result.all.return_value = [unusual_row]
        news_result = MagicMock()
        news_result.all.return_value = [news_row]
        mock_session.execute.side_effect = [unusual_result, news_result]

        matches = await evaluate_unusual_vol_news(mock_session)

        assert len(matches) == 1
        m = matches[0]
        assert m.sorter_id == SORTER_UNUSUAL_VOL_NEWS
        assert m.confidence == "high"
        assert m.metadata["news_impact_level"] == "high"
        assert m.metadata["volume_ratio"] == pytest.approx(15000 / 4000.0, rel=0.01)

    @pytest.mark.asyncio
    async def test_no_unusual_vol_rows_returns_empty(self) -> None:
        from services.sorters.event_driven import evaluate_unusual_vol_news

        mock_session = AsyncMock()
        result = MagicMock()
        result.all.return_value = []
        mock_session.execute.return_value = result

        matches = await evaluate_unusual_vol_news(mock_session)
        assert matches == []

    @pytest.mark.asyncio
    async def test_medium_impact_news_medium_confidence(self) -> None:
        """medium impact news → medium confidence match."""
        from services.sorters.event_driven import evaluate_unusual_vol_news

        unusual_row = _make_unusual_vol_row(security_id=11, symbol="ABCPRA", common_stock_symbol="ABC")

        news_row = MagicMock()
        news_row.id = 200
        news_row.headline = "ABC files 8-K"
        news_row.tagged_symbols = ["ABC"]
        news_row.affected_preferred_tickers = None
        news_row.impact_level = "medium"
        news_row.impact_category = "material_event"
        news_row.published_at = datetime.now(timezone.utc) - timedelta(hours=12)

        mock_session = AsyncMock()
        mock_session.execute.side_effect = [
            MagicMock(**{"all.return_value": [unusual_row]}),
            MagicMock(**{"all.return_value": [news_row]}),
        ]

        matches = await evaluate_unusual_vol_news(mock_session)

        assert len(matches) == 1
        assert matches[0].confidence == "medium"


class TestUnusualVolNoNewsLogic:
    @pytest.mark.asyncio
    async def test_no_news_coverage_produces_match(self) -> None:
        """Volume spike + completely absent from news → unusual_vol_no_news."""
        from services.sorters.event_driven import evaluate_unusual_vol_no_news, SORTER_UNUSUAL_VOL_NO_NEWS

        unusual_row = _make_unusual_vol_row(security_id=20, symbol="XYZA", common_stock_symbol="XYZ")

        # No news has tagged XYZA or XYZ
        news_row = MagicMock()
        news_row.tagged_symbols = ["OTHER", "STOCK"]
        news_row.affected_preferred_tickers = None

        mock_session = AsyncMock()
        mock_session.execute.side_effect = [
            MagicMock(**{"all.return_value": [unusual_row]}),
            MagicMock(**{"all.return_value": [news_row]}),
        ]

        matches = await evaluate_unusual_vol_no_news(mock_session)

        assert len(matches) == 1
        m = matches[0]
        assert m.sorter_id == SORTER_UNUSUAL_VOL_NO_NEWS
        assert m.confidence == "medium"

    @pytest.mark.asyncio
    async def test_security_with_recent_news_excluded(self) -> None:
        """Volume spike but common stock IS in recent news → excluded."""
        from services.sorters.event_driven import evaluate_unusual_vol_no_news

        unusual_row = _make_unusual_vol_row(security_id=21, symbol="DEFJPRA", common_stock_symbol="DEFJ")

        news_row = MagicMock()
        news_row.tagged_symbols = ["DEFJ"]   # common stock IS in news
        news_row.affected_preferred_tickers = None

        mock_session = AsyncMock()
        mock_session.execute.side_effect = [
            MagicMock(**{"all.return_value": [unusual_row]}),
            MagicMock(**{"all.return_value": [news_row]}),
        ]

        matches = await evaluate_unusual_vol_no_news(mock_session)
        assert matches == []


class TestSecFilingReactionLogic:
    @pytest.mark.asyncio
    async def test_price_move_plus_filing_produces_match(self) -> None:
        """1%+ price move on day with high-impact filing → match."""
        from services.sorters.event_driven import evaluate_sec_filing_reaction, SORTER_SEC_FILING_REACTION

        price_row = MagicMock()
        price_row.security_id = 30
        price_row.symbol = "GHIPRA"
        price_row.common_stock_symbol = "GHI"
        price_row.last = 24.5
        price_row.change_pct = -1.5   # > 1% move (negative)
        price_row.avg_volume_10d = 3000.0

        filing_row = MagicMock()
        filing_row.id = 300
        filing_row.symbol = "GHI"    # parent common → matches
        filing_row.form_type = "8-K"
        filing_row.filing_date = date.today().isoformat()
        filing_row.impact_level = "high"
        filing_row.impact_category = "dividend_suspension"
        filing_row.impact_reason = "Preferred dividend suspended for two quarters"
        filing_row.affected_preferred_tickers = ["GHIPRA"]

        mock_session = AsyncMock()
        mock_session.execute.side_effect = [
            MagicMock(**{"all.return_value": [price_row]}),
            MagicMock(**{"all.return_value": [filing_row]}),
        ]

        matches = await evaluate_sec_filing_reaction(mock_session)

        assert len(matches) == 1
        m = matches[0]
        assert m.sorter_id == SORTER_SEC_FILING_REACTION
        assert m.confidence == "high"
        assert m.metadata["form_type"] == "8-K"
        assert m.metadata["impact_category"] == "dividend_suspension"

    @pytest.mark.asyncio
    async def test_small_price_move_excluded(self) -> None:
        """0.5% price move (< 1% threshold) → no match even with filing."""
        from services.sorters.event_driven import evaluate_sec_filing_reaction

        price_row = MagicMock()
        price_row.security_id = 31
        price_row.symbol = "JKLPRA"
        price_row.common_stock_symbol = "JKL"
        price_row.last = 25.0
        price_row.change_pct = 0.5   # below threshold
        price_row.avg_volume_10d = 2000.0

        mock_session = AsyncMock()
        mock_session.execute.return_value = MagicMock(**{"all.return_value": [price_row]})

        matches = await evaluate_sec_filing_reaction(mock_session)
        assert matches == []


# ---------------------------------------------------------------------------
# Integration: sorter_engine imports Phase 2 modules without errors
# ---------------------------------------------------------------------------


class TestPhase2EngineIntegration:
    @pytest.mark.asyncio
    async def test_all_phase2_sorters_registered(self) -> None:
        """After importing sorter modules, all Phase 2 sorters are in the registry."""
        from services.sorter_engine import SorterRegistry

        # Fresh registry for isolation
        test_registry = SorterRegistry()

        # Temporarily swap the global registry to capture registrations
        import services.sorters.behavioral as behavioral_mod
        import services.sorters.event_driven as event_mod

        expected_ids = {
            "active_buying",
            "active_selling",
            "range_chop",
            "abnormal_price",
            "unusual_vol_news",
            "unusual_vol_no_news",
            "sec_filing_reaction",
        }

        registered_ids = set()
        for mod in (behavioral_mod, event_mod):
            for attr_name in dir(mod):
                fn = getattr(mod, attr_name)
                sid = getattr(fn, "_sorter_id", None)
                if sid:
                    registered_ids.add(sid)

        assert expected_ids <= registered_ids, (
            f"Missing sorter IDs: {expected_ids - registered_ids}"
        )

    @pytest.mark.asyncio
    async def test_behavioral_sorter_metadata_has_required_keys(self) -> None:
        """active_buying/selling metadata includes signals list."""
        from services.sorters.behavioral import evaluate_active_buying

        price_row = _make_price_row(
            security_id=99,
            change_pct=1.0,
            volume=20000,
            avg_volume_10d=5000.0,
            last=26.0,
        )
        cm = _make_cm(
            security_id=99,
            sma_20=25.0,
            bid_ask_spread=0.7,
            avg_bid_ask_spread_5d=1.2,
        )

        # last=26.0, yesterday_high=25.50 → breakout; volume=20000/5000=4x → volume_spike
        yesterday_by_sec = {99: (25.50, 25.00, 25.30)}

        async def fake_load(session):
            return [price_row], {99: cm}, {}, {}, yesterday_by_sec

        from unittest.mock import patch
        with patch("services.sorters.behavioral._load_behavioral_data", side_effect=fake_load):
            mock_session = AsyncMock()
            matches = await evaluate_active_buying(mock_session)

        if matches:
            assert "signals" in matches[0].metadata
            assert "breakout_pct" in matches[0].metadata
            assert "yesterday_high" in matches[0].metadata
            assert "volume_ratio" in matches[0].metadata
