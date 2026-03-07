import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Response

from routers import groups
from services.grouping import sp_rating_bucket_for_value


def test_sp_rating_bucket_for_value_maps_expected_buckets() -> None:
    assert sp_rating_bucket_for_value("BBB-") == "Investment Grade"
    assert sp_rating_bucket_for_value("BB+") == "Speculative Grade"
    assert sp_rating_bucket_for_value("NR") == "Not Rated"
    assert sp_rating_bucket_for_value(None) == "Not Rated"


def test_get_groups_sets_cache_header_and_returns_payload() -> None:
    rows = [
        SimpleNamespace(
            group_value="MORTGAGE",
            count=87,
            avg_cy="8.9200",
            avg_ytw="9.1500",
            avg_last="21.4000",
            avg_par_stripped_pct="85.6000",
            total_market_cap="4200000000",
        ),
        SimpleNamespace(
            group_value="BANKING",
            count=142,
            avg_cy="6.7500",
            avg_ytw="7.1000",
            avg_last="23.8000",
            avg_par_stripped_pct="95.2000",
            total_market_cap="12600000000",
        ),
    ]

    class FakeResult:
        def all(self):
            return rows

    class FakeDB:
        async def execute(self, _stmt):
            return FakeResult()

    response = Response()
    payload = asyncio.run(groups.get_groups(response=response, by="sector", db=FakeDB()))

    assert response.headers["Cache-Control"] == "max-age=120, stale-while-revalidate=60"
    assert payload.group_by == "sector"
    assert len(payload.data) == 2
    assert payload.data[0].group_value == "MORTGAGE"
    assert payload.data[0].count == 87
    assert payload.data[0].avg_cy == 8.92
    assert payload.data[0].avg_ytw == 9.15
    assert payload.data[0].avg_last == 21.4
    assert payload.data[0].avg_par_stripped_pct == 85.6
    assert payload.data[0].total_market_cap == 4_200_000_000.0


def test_get_groups_accepts_rate_type_dimension() -> None:
    rows = [
        SimpleNamespace(
            group_value="Fix-Float",
            count=12,
            avg_cy="7.1100",
            avg_ytw="7.4400",
            avg_last="23.1000",
            avg_par_stripped_pct="92.3000",
            total_market_cap="900000000",
        )
    ]

    class FakeResult:
        def all(self):
            return rows

    class FakeDB:
        async def execute(self, _stmt):
            return FakeResult()

    payload = asyncio.run(groups.get_groups(response=Response(), by="rate_type", db=FakeDB()))

    assert payload.group_by == "rate_type"
    assert payload.data[0].group_value == "Fix-Float"


def test_get_groups_rejects_unsupported_dimension() -> None:
    class FakeDB:
        async def execute(self, _stmt):
            raise AssertionError("DB should not be queried for invalid dimensions")

    response = Response()
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(groups.get_groups(response=response, by="unsupported_dimension", db=FakeDB()))

    assert exc_info.value.status_code == 400
    assert "Unsupported group dimension" in str(exc_info.value.detail)

