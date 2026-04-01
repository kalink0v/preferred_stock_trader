"""Unit tests for PFF ETF holdings deduplication helpers."""

from __future__ import annotations

from datetime import date

from jobs.dedupe_pff_etf_holdings import _canonical_ticker_key, _keeper_sort_tuple
from models.etf_holding import EtfHolding

_D = date(2024, 1, 2)


def test_canonical_key_prefers_security_symbol() -> None:
    assert (
        _canonical_ticker_key(
            security_id=1,
            security_symbol="ABC",
            raw_ticker="XYZ",
            row_id=10,
        )
        == "ABC"
    )


def test_canonical_key_falls_back_to_raw() -> None:
    assert (
        _canonical_ticker_key(
            security_id=None,
            security_symbol=None,
            raw_ticker="  pfx  ",
            row_id=5,
        )
        == "PFX"
    )


def test_keeper_sort_prefers_matched_over_unmatched() -> None:
    matched = EtfHolding(
        id=1,
        etf_symbol="PFF",
        security_id=100,
        snapshot_date=_D,
        market_value=100.0,
    )
    unmatched = EtfHolding(
        id=2,
        etf_symbol="PFF",
        security_id=None,
        snapshot_date=_D,
        market_value=999.0,
    )
    rows = sorted([unmatched, matched], key=_keeper_sort_tuple)
    assert rows[0].id == 1


def test_keeper_sort_higher_market_value_when_both_unmatched() -> None:
    a = EtfHolding(
        id=1,
        etf_symbol="PFF",
        security_id=None,
        snapshot_date=_D,
        market_value=10.0,
    )
    b = EtfHolding(
        id=2,
        etf_symbol="PFF",
        security_id=None,
        snapshot_date=_D,
        market_value=50.0,
    )
    rows = sorted([a, b], key=_keeper_sort_tuple)
    assert rows[0].id == 2
