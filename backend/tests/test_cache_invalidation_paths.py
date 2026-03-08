import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from jobs import fetch_prices
from routers import calculations
from services.fmp_service import FMPPriceQuote


class FakeScalarAllResult:
    def __init__(self, rows) -> None:
        self.rows = rows

    def all(self):
        return self.rows


class FakeScalarsResult:
    def __init__(self, rows) -> None:
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self) -> None:
        self.execute_calls = 0
        self.commits = 0
        self.added = []

    async def execute(self, _stmt):
        self.execute_calls += 1
        if self.execute_calls == 1:
            return FakeScalarAllResult([(1, "ABRPD")])
        if self.execute_calls == 2:
            return FakeScalarsResult([])
        raise AssertionError("Unexpected extra query")

    def add(self, item) -> None:
        self.added.append(item)

    async def commit(self) -> None:
        self.commits += 1


class FakeSessionContext:
    def __init__(self, session: FakeSession) -> None:
        self.session = session

    async def __aenter__(self) -> FakeSession:
        return self.session

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None


def test_fetch_and_store_prices_invalidates_security_cache(monkeypatch) -> None:
    quote = FMPPriceQuote(
        symbol="ABRPD",
        fmp_symbol="ABRPD",
        price=17.45,
        change=0.22,
        change_pct=1.25,
        volume=1000,
        day_high=None,
        day_low=None,
        year_high=None,
        year_low=None,
        market_cap=None,
        prev_close=17.23,
        open=None,
        avg50=None,
        avg200=None,
        timestamp=datetime.now(tz=timezone.utc),
    )

    async def fake_fetch_prices_for_universe(**_kwargs):
        return fetch_prices.PriceFetchResult(
            requested_symbols=1,
            fetched_quotes=1,
            quotes=[quote],
        )

    async def fake_run_cy_batch(_session, symbols):
        assert symbols == ["ABRPD"]
        return {"processed": 1, "updated": 1, "created": 0, "skipped": 0}

    invalidated = {}
    session = FakeSession()

    monkeypatch.setattr(fetch_prices, "fetch_prices_for_universe", fake_fetch_prices_for_universe)
    monkeypatch.setattr(fetch_prices, "run_cy_batch", fake_run_cy_batch)
    monkeypatch.setattr(
        fetch_prices,
        "invalidate_securities_cache",
        lambda symbols: invalidated.setdefault("symbols", symbols),
    )

    result = asyncio.run(
        fetch_prices.fetch_and_store_prices_for_universe(
            session_maker=lambda: FakeSessionContext(session)
        )
    )

    assert result.stored_quotes == 1
    assert invalidated["symbols"] == ["ABRPD"]
    assert session.commits == 2
    assert len(session.added) == 1


def test_run_calculations_invalidates_security_cache_after_commit(monkeypatch) -> None:
    class FakeDB:
        def __init__(self) -> None:
            self.committed = False

        async def commit(self) -> None:
            self.committed = True

    async def fake_run_cy_batch(_db, symbols):
        assert symbols == ["ABRPD"]
        return {"processed": 1, "updated": 1, "created": 0, "skipped": 0}

    invalidated = {}
    db = FakeDB()

    monkeypatch.setattr(calculations, "run_cy_batch", fake_run_cy_batch)
    monkeypatch.setattr(
        calculations,
        "invalidate_securities_cache",
        lambda symbols: invalidated.setdefault("symbols", symbols),
    )

    payload = asyncio.run(
        calculations.run_calculations(
            db=db,
            body=calculations.RunCalculationsRequest(symbols=["ABRPD"]),
            _current_user=SimpleNamespace(id=1),
        )
    )

    assert db.committed is True
    assert invalidated["symbols"] == ["ABRPD"]
    assert payload.processed == 1
