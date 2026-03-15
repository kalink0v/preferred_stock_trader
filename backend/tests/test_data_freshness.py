from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from services.data_freshness import check_data_freshness


class _ScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class _FakeSession:
    def __init__(self, values):
        self._values = list(values)

    async def execute(self, _stmt):
        if not self._values:
            raise AssertionError("Unexpected execute() call with no prepared values.")
        return _ScalarResult(self._values.pop(0))


class _FakeSessionContext:
    def __init__(self, values):
        self._session = _FakeSession(values)

    async def __aenter__(self):
        return self._session

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _FakeSessionMaker:
    def __init__(self, values):
        self._values = values

    def __call__(self):
        return _FakeSessionContext(self._values)


def _session_values(
    *,
    price_at: datetime | None,
    sofr_date: date | None,
    ishares_date: date | None,
    invesco_date: date | None,
    first_trust_date: date | None,
    news_at: datetime | None,
):
    return [price_at, sofr_date, ishares_date, invesco_date, first_trust_date, news_at]


def _check_by_source(report, source: str):
    return next(item for item in report.checks if item.source == source)


@pytest.mark.asyncio
async def test_prices_fresh_when_10_minutes_old_during_market_hours() -> None:
    checked_at = datetime(2026, 3, 10, 15, 0, tzinfo=timezone.utc)  # 11:00 ET
    report = await check_data_freshness(
        _checked_at=checked_at,
        _session_maker=_FakeSessionMaker(
            _session_values(
                price_at=checked_at - timedelta(minutes=10),
                sofr_date=date(2026, 3, 9),
                ishares_date=date(2026, 3, 9),
                invesco_date=date(2026, 3, 9),
                first_trust_date=date(2026, 3, 9),
                news_at=checked_at - timedelta(minutes=10),
            )
        ),
    )

    assert report.is_market_hours is True
    assert _check_by_source(report, "prices").is_fresh is True


@pytest.mark.asyncio
async def test_prices_stale_when_45_minutes_old_during_market_hours() -> None:
    checked_at = datetime(2026, 3, 10, 15, 0, tzinfo=timezone.utc)  # 11:00 ET
    report = await check_data_freshness(
        _checked_at=checked_at,
        _session_maker=_FakeSessionMaker(
            _session_values(
                price_at=checked_at - timedelta(minutes=45),
                sofr_date=date(2026, 3, 9),
                ishares_date=date(2026, 3, 9),
                invesco_date=date(2026, 3, 9),
                first_trust_date=date(2026, 3, 9),
                news_at=checked_at - timedelta(minutes=10),
            )
        ),
    )

    prices = _check_by_source(report, "prices")
    assert prices.is_fresh is False
    assert prices.staleness_seconds is not None


@pytest.mark.asyncio
async def test_prices_old_outside_market_hours_are_marked_fresh() -> None:
    checked_at = datetime(2026, 3, 10, 2, 0, tzinfo=timezone.utc)  # 22:00 ET previous day
    report = await check_data_freshness(
        _checked_at=checked_at,
        _session_maker=_FakeSessionMaker(
            _session_values(
                price_at=checked_at - timedelta(minutes=45),
                sofr_date=date(2026, 3, 9),
                ishares_date=date(2026, 3, 9),
                invesco_date=date(2026, 3, 9),
                first_trust_date=date(2026, 3, 9),
                news_at=checked_at - timedelta(minutes=10),
            )
        ),
    )

    assert report.is_market_hours is False
    assert _check_by_source(report, "prices").is_fresh is True


@pytest.mark.asyncio
async def test_sofr_yesterday_is_fresh() -> None:
    checked_at = datetime(2026, 3, 10, 15, 0, tzinfo=timezone.utc)
    report = await check_data_freshness(
        _checked_at=checked_at,
        _session_maker=_FakeSessionMaker(
            _session_values(
                price_at=checked_at - timedelta(minutes=5),
                sofr_date=date(2026, 3, 9),
                ishares_date=date(2026, 3, 9),
                invesco_date=date(2026, 3, 9),
                first_trust_date=date(2026, 3, 9),
                news_at=checked_at - timedelta(minutes=10),
            )
        ),
    )

    assert _check_by_source(report, "benchmark_rates").is_fresh is True


@pytest.mark.asyncio
async def test_sofr_four_calendar_days_ago_spanning_weekend_is_fresh() -> None:
    checked_at = datetime(2026, 3, 9, 15, 0, tzinfo=timezone.utc)  # Monday
    report = await check_data_freshness(
        _checked_at=checked_at,
        _session_maker=_FakeSessionMaker(
            _session_values(
                price_at=checked_at - timedelta(minutes=5),
                sofr_date=date(2026, 3, 5),  # Thursday (4 calendar days ago, 2 business days)
                ishares_date=date(2026, 3, 5),
                invesco_date=date(2026, 3, 5),
                first_trust_date=date(2026, 3, 5),
                news_at=checked_at - timedelta(minutes=10),
            )
        ),
    )

    assert _check_by_source(report, "benchmark_rates").is_fresh is True


@pytest.mark.asyncio
async def test_sofr_five_business_days_ago_is_stale() -> None:
    checked_at = datetime(2026, 3, 9, 15, 0, tzinfo=timezone.utc)  # Monday
    report = await check_data_freshness(
        _checked_at=checked_at,
        _session_maker=_FakeSessionMaker(
            _session_values(
                price_at=checked_at - timedelta(minutes=5),
                sofr_date=date(2026, 3, 2),  # Previous Monday
                ishares_date=date(2026, 3, 5),
                invesco_date=date(2026, 3, 5),
                first_trust_date=date(2026, 3, 5),
                news_at=checked_at - timedelta(minutes=10),
            )
        ),
    )

    assert _check_by_source(report, "benchmark_rates").is_fresh is False


@pytest.mark.asyncio
async def test_news_30_minutes_fresh_and_90_minutes_stale() -> None:
    checked_at = datetime(2026, 3, 10, 15, 0, tzinfo=timezone.utc)

    fresh_report = await check_data_freshness(
        _checked_at=checked_at,
        _session_maker=_FakeSessionMaker(
            _session_values(
                price_at=checked_at - timedelta(minutes=5),
                sofr_date=date(2026, 3, 9),
                ishares_date=date(2026, 3, 9),
                invesco_date=date(2026, 3, 9),
                first_trust_date=date(2026, 3, 9),
                news_at=checked_at - timedelta(minutes=30),
            )
        ),
    )
    stale_report = await check_data_freshness(
        _checked_at=checked_at,
        _session_maker=_FakeSessionMaker(
            _session_values(
                price_at=checked_at - timedelta(minutes=5),
                sofr_date=date(2026, 3, 9),
                ishares_date=date(2026, 3, 9),
                invesco_date=date(2026, 3, 9),
                first_trust_date=date(2026, 3, 9),
                news_at=checked_at - timedelta(minutes=90),
            )
        ),
    )

    assert _check_by_source(fresh_report, "news").is_fresh is True
    assert _check_by_source(stale_report, "news").is_fresh is False


@pytest.mark.asyncio
async def test_overall_status_degraded_and_unhealthy_thresholds() -> None:
    checked_at = datetime(2026, 3, 10, 15, 0, tzinfo=timezone.utc)

    degraded_report = await check_data_freshness(
        _checked_at=checked_at,
        _session_maker=_FakeSessionMaker(
            _session_values(
                price_at=checked_at - timedelta(minutes=5),
                sofr_date=date(2026, 2, 27),  # stale
                ishares_date=date(2026, 3, 9),
                invesco_date=date(2026, 3, 9),
                first_trust_date=date(2026, 3, 9),
                news_at=checked_at - timedelta(minutes=10),
            )
        ),
    )
    unhealthy_report = await check_data_freshness(
        _checked_at=checked_at,
        _session_maker=_FakeSessionMaker(
            _session_values(
                price_at=checked_at - timedelta(minutes=90),  # stale
                sofr_date=date(2026, 2, 27),  # stale
                ishares_date=date(2026, 3, 9),
                invesco_date=date(2026, 2, 27),  # stale
                first_trust_date=date(2026, 2, 27),  # stale
                news_at=checked_at - timedelta(minutes=90),  # stale
            )
        ),
    )

    assert degraded_report.overall_status == "degraded"
    assert unhealthy_report.overall_status == "unhealthy"
