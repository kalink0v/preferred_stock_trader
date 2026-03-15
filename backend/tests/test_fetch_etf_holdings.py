from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pytest

import jobs.fetch_etf_holdings as etf_job
from services.circuit_breaker import CircuitBreaker


@dataclass
class _FakeFetchResult:
    holdings: list[object]
    errors: list[str]
    snapshot_date: date | None


@pytest.mark.asyncio
async def test_invesco_circuit_opens_after_three_failures_and_skips_next_attempt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    invesco_calls = 0

    async def _failing_invesco_fetch(_symbol: str) -> _FakeFetchResult:
        nonlocal invesco_calls
        invesco_calls += 1
        return _FakeFetchResult(holdings=[], errors=["playwright timeout"], snapshot_date=None)

    monkeypatch.setattr(etf_job, "INVESCO_ETF_SYMBOLS", frozenset({"PGX"}))
    monkeypatch.setattr(etf_job, "ISHARES_ETF_SYMBOLS", frozenset())
    monkeypatch.setattr(etf_job, "FIRST_TRUST_ETF_SYMBOLS", frozenset())
    monkeypatch.setattr(etf_job, "_invesco_circuit", CircuitBreaker("invesco_test", 3, 3600))
    monkeypatch.setattr(etf_job, "fetch_invesco_holdings", _failing_invesco_fetch)

    for _ in range(3):
        with pytest.raises(RuntimeError):
            await etf_job._fetch_holdings_for_etf("PGX", fmp_service=None)

    with pytest.raises(RuntimeError, match="circuit is OPEN"):
        await etf_job._fetch_holdings_for_etf("PGX", fmp_service=None)

    assert invesco_calls == 3


@pytest.mark.asyncio
async def test_ishares_fetch_unaffected_by_invesco_circuit_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ishares_calls = 0

    def _ok_ishares_fetch(_symbol: str) -> _FakeFetchResult:
        nonlocal ishares_calls
        ishares_calls += 1
        return _FakeFetchResult(holdings=[object()], errors=[], snapshot_date=date(2026, 1, 1))

    invesco_breaker = CircuitBreaker("invesco_test", 1, 3600)
    invesco_breaker.record_failure()
    assert invesco_breaker.state == "open"

    monkeypatch.setattr(etf_job, "_invesco_circuit", invesco_breaker)
    monkeypatch.setattr(etf_job, "ISHARES_ETF_SYMBOLS", frozenset({"PFF"}))
    monkeypatch.setattr(etf_job, "INVESCO_ETF_SYMBOLS", frozenset({"PGX"}))
    monkeypatch.setattr(etf_job, "FIRST_TRUST_ETF_SYMBOLS", frozenset())
    monkeypatch.setattr(etf_job, "fetch_ishares_holdings", _ok_ishares_fetch)

    holdings, source, snapshot_date = await etf_job._fetch_holdings_for_etf("PFF", fmp_service=None)

    assert source == "ishares"
    assert snapshot_date == date(2026, 1, 1)
    assert len(holdings) == 1
    assert ishares_calls == 1


def test_get_scraper_circuit_status_returns_expected_structure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(etf_job, "_invesco_circuit", CircuitBreaker("invesco_test", 3, 3600))
    monkeypatch.setattr(etf_job, "_first_trust_circuit", CircuitBreaker("first_trust_test", 3, 3600))

    status = etf_job.get_scraper_circuit_status()

    assert set(status.keys()) == {"invesco", "first_trust"}
    assert status["invesco"]["name"] == "invesco_test"
    assert status["first_trust"]["name"] == "first_trust_test"


@pytest.mark.asyncio
async def test_invesco_bypass_allows_manual_fetch_even_when_circuit_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _ok_invesco_fetch(_symbol: str) -> _FakeFetchResult:
        return _FakeFetchResult(holdings=[object()], errors=[], snapshot_date=date(2026, 1, 2))

    circuit = CircuitBreaker("invesco_test", 1, 3600)
    circuit.record_failure()
    assert circuit.state == "open"

    monkeypatch.setattr(etf_job, "INVESCO_ETF_SYMBOLS", frozenset({"PGX"}))
    monkeypatch.setattr(etf_job, "ISHARES_ETF_SYMBOLS", frozenset())
    monkeypatch.setattr(etf_job, "FIRST_TRUST_ETF_SYMBOLS", frozenset())
    monkeypatch.setattr(etf_job, "_invesco_circuit", circuit)
    monkeypatch.setattr(etf_job, "fetch_invesco_holdings", _ok_invesco_fetch)

    holdings, source, snapshot_date = await etf_job._fetch_holdings_for_etf(
        "PGX",
        fmp_service=None,
        bypass_circuit_breaker=True,
    )

    assert source == "invesco"
    assert snapshot_date == date(2026, 1, 2)
    assert len(holdings) == 1
    assert circuit.state == "closed"
