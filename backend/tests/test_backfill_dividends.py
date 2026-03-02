from __future__ import annotations

from datetime import date

from jobs.backfill_dividends import _is_suspended, _resolved_frequency
from services.fmp_service import FMPDividend


def _sample_dividend(*, frequency_per_year: int | None, amount: float | None) -> FMPDividend:
    return FMPDividend(
        symbol="ABR-PD",
        amount=amount,
        adj_dividend=amount,
        ex_date=date(2025, 11, 15),
        payment_date=date(2025, 11, 30),
        declaration_date=date(2025, 10, 20),
        record_date=date(2025, 11, 16),
        frequency="Quarterly",
        frequency_per_year=frequency_per_year,
    )


def test_resolved_frequency_prefers_fmp_value() -> None:
    dividend = _sample_dividend(frequency_per_year=12, amount=0.12)
    assert _resolved_frequency(dividend, security_frequency=4) == 12


def test_resolved_frequency_falls_back_to_security_frequency() -> None:
    dividend = _sample_dividend(frequency_per_year=None, amount=0.12)
    assert _resolved_frequency(dividend, security_frequency=4) == 4


def test_is_suspended_true_for_zero_or_negative_amount() -> None:
    assert _is_suspended(0.0) is True
    assert _is_suspended(-0.01) is True


def test_is_suspended_false_for_positive_or_missing_amount() -> None:
    assert _is_suspended(0.0001) is False
    assert _is_suspended(None) is False
