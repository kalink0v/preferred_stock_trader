import asyncio
from datetime import datetime, timezone

import pytest
from fastapi import Response

from models.calculated_metric import CalculatedMetric
from models.price import Price
from models.security import Security
from routers import securities
from services.api_cache import APICache


class FakeCacheClient:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def get(self, key: str):
        return self.store.get(key)

    def setex(self, key: str, _ttl: int, value: str) -> None:
        self.store[key] = value

    def delete(self, *keys: str) -> int:
        deleted = 0
        for key in keys:
            if key in self.store:
                deleted += 1
                del self.store[key]
        return deleted

    def scan_iter(self, match: str):
        prefix = match[:-1] if match.endswith("*") else match
        for key in list(self.store):
            if key.startswith(prefix):
                yield key


class FakeScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar(self):
        return self.value

    def scalar_one_or_none(self):
        return self.value


class FakeRowsResult:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows

    def first(self):
        return self.rows[0] if self.rows else None


class SequenceDB:
    def __init__(self, results) -> None:
        self._results = list(results)
        self.execute_calls = 0

    async def execute(self, _stmt):
        self.execute_calls += 1
        if not self._results:
            raise AssertionError("DB should not have been queried again")
        return self._results.pop(0)


def _build_security() -> Security:
    return Security(
        id=1,
        symbol="ABRPD",
        company_name="Arbor Realty Trust Preferred",
        par=25.0,
        is_cumulative=True,
        is_suspended=False,
    )


def _build_price() -> Price:
    return Price(
        security_id=1,
        last=17.45,
        change_pct=1.25,
        net_change=0.22,
        fetched_at=datetime(2026, 3, 8, 12, 0, tzinfo=timezone.utc),
    )


def _build_calc() -> CalculatedMetric:
    return CalculatedMetric(
        security_id=1,
        cy=9.1335,
        ytw=9.1398,
    )


@pytest.fixture
def fake_cache(monkeypatch) -> APICache:
    cache = APICache(client=FakeCacheClient())
    monkeypatch.setattr(securities, "get_api_cache", lambda: cache)
    return cache


def test_get_securities_returns_cached_payload_on_repeat_call(fake_cache, monkeypatch) -> None:
    row = (_build_security(), _build_price(), _build_calc(), None, None, None, None, *([None] * 28))
    db = SequenceDB(
        [
            FakeScalarResult(1),
            FakeScalarResult(datetime(2026, 3, 8, 12, 0, tzinfo=timezone.utc)),
            FakeRowsResult([row]),
        ]
    )

    async def fake_fetch_latest_benchmark_rates(_db):
        return {}

    monkeypatch.setattr(securities, "_fetch_latest_benchmark_rates", fake_fetch_latest_benchmark_rates)

    response = Response()
    first_payload = asyncio.run(
        securities.get_securities(
            response=response,
            db=db,
            page=1,
            limit=50,
            sort="symbol",
            order="asc",
            search=None,
            common_stock=None,
            sector=None,
            gics_industry=None,
            security_type=None,
            fi_type=None,
            rate_type=None,
            seniority=None,
            exchange=None,
            sp_rating_bucket=None,
            benchmark_type=None,
            filter_model_json=None,
        )
    )
    assert response.headers["X-Cache"] == "MISS"
    assert db.execute_calls == 3
    assert first_payload.data[0].symbol == "ABRPD"

    cached_response = Response()
    cached_payload = asyncio.run(
        securities.get_securities(
            response=cached_response,
            db=SequenceDB([]),
            page=1,
            limit=50,
            sort="symbol",
            order="asc",
            search=None,
            common_stock=None,
            sector=None,
            gics_industry=None,
            security_type=None,
            fi_type=None,
            rate_type=None,
            seniority=None,
            exchange=None,
            sp_rating_bucket=None,
            benchmark_type=None,
            filter_model_json=None,
        )
    )
    assert cached_response.headers["X-Cache"] == "HIT"
    assert cached_payload.data[0].symbol == "ABRPD"


def test_get_security_returns_cached_payload_on_repeat_call(fake_cache) -> None:
    row = (_build_security(), _build_price(), _build_calc(), None, None, None, None, *([None] * 28))
    db = SequenceDB([FakeRowsResult([row])])

    response = Response()
    first_payload = asyncio.run(securities.get_security("ABRPD", response=response, db=db))
    assert response.headers["X-Cache"] == "MISS"
    assert db.execute_calls == 1
    assert first_payload.symbol == "ABRPD"

    cached_response = Response()
    cached_payload = asyncio.run(
        securities.get_security("ABRPD", response=cached_response, db=SequenceDB([]))
    )
    assert cached_response.headers["X-Cache"] == "HIT"
    assert cached_payload.symbol == "ABRPD"


def test_get_securities_allows_optional_auth_for_common_stock_filters(fake_cache, monkeypatch) -> None:
    row = (_build_security(), _build_price(), _build_calc(), None, None, None, None, *([None] * 28))
    db = SequenceDB(
        [
            FakeScalarResult(1),
            FakeScalarResult(datetime(2026, 3, 8, 12, 0, tzinfo=timezone.utc)),
            FakeRowsResult([row]),
        ]
    )

    async def fake_fetch_latest_benchmark_rates(_db):
        return {}

    monkeypatch.setattr(securities, "_fetch_latest_benchmark_rates", fake_fetch_latest_benchmark_rates)

    response = Response()
    payload = asyncio.run(
        securities.get_securities(
            response=response,
            db=db,
            page=1,
            limit=200,
            sort="symbol",
            order="asc",
            search=None,
            common_stock="ABR",
            sector=None,
            gics_industry=None,
            security_type=None,
            fi_type=None,
            rate_type=None,
            seniority=None,
            exchange=None,
            sp_rating_bucket=None,
            benchmark_type=None,
            filter_model_json=None,
            current_user=None,
        )
    )

    assert payload.data[0].symbol == "ABRPD"
    assert payload.limit == 50
    assert response.headers["X-Tier-Limited"] == "true"
