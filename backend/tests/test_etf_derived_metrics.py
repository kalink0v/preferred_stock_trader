from routers.securities import _compute_etf_volume_pct


def test_compute_etf_volume_pct_with_valid_inputs() -> None:
    result = _compute_etf_volume_pct([100, -50, None, 25.5], daily_volume=10000)
    assert result == 1.755


def test_compute_etf_volume_pct_requires_positive_volume() -> None:
    assert _compute_etf_volume_pct([100, 50], daily_volume=0) is None
    assert _compute_etf_volume_pct([100, 50], daily_volume=None) is None


def test_compute_etf_volume_pct_ignores_invalid_and_empty_deltas() -> None:
    assert _compute_etf_volume_pct([None, "bad", 0], daily_volume=1000) is None
