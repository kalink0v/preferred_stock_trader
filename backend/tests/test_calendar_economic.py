from __future__ import annotations

from datetime import datetime, timezone

import pytest

from routers import dashboard
from routers.dashboard import ECONOMIC_DISPLAY_TZ
from services.fmp_service import FMPEconomicEvent


def test_actual_vs_estimate_change_percentage_uses_estimate_baseline() -> None:
    assert dashboard._actual_vs_estimate_change_percentage(110.0, 100.0) == pytest.approx(10.0)
    assert dashboard._actual_vs_estimate_change_percentage(-0.096, -0.112) == pytest.approx(14.2857, rel=1e-4)
    assert dashboard._actual_vs_estimate_change_percentage(1.0, 0.0) is None
    assert dashboard._actual_vs_estimate_change_percentage(None, 5.0) is None


def test_build_calendar_economic_response_groups_month_and_prioritizes_us_events() -> None:
    # Times are interpreted as UTC (FMP) and displayed/bucketed in America/New_York.
    # March 2024 is EST (UTC-5) before DST (March 10).
    events = [
        FMPEconomicEvent(
            event="Tokyo CPI",
            date=datetime(2024, 3, 1, 12, 0, tzinfo=timezone.utc),
            country="JP",
            currency="JPY",
            actual=2.1,
            previous=2.0,
            estimate=2.0,
            change=0.1,
            impact="High",
            change_percentage=None,
        ),
        FMPEconomicEvent(
            event="US Non-Farm Payrolls",
            date=datetime(2024, 3, 1, 13, 30, tzinfo=timezone.utc),
            country="US",
            currency="USD",
            actual=250.0,
            previous=210.0,
            estimate=200.0,
            change=40.0,
            impact="High",
            change_percentage=None,
        ),
        FMPEconomicEvent(
            event="Canada PMI",
            date=datetime(2024, 3, 1, 14, 0, tzinfo=timezone.utc),
            country="CA",
            currency="CAD",
            actual=49.0,
            previous=50.0,
            estimate=50.0,
            change=-1.0,
            impact="Low",
            change_percentage=None,
        ),
        FMPEconomicEvent(
            event="April Event",
            date=datetime(2024, 4, 2, 12, 0, tzinfo=timezone.utc),
            country="US",
            currency="USD",
            actual=1.0,
            previous=1.0,
            estimate=1.0,
            change=0.0,
            impact="Medium",
            change_percentage=None,
        ),
    ]

    response = dashboard._build_calendar_economic_response(events, year=2024, month=3)

    assert response.year == 2024
    assert response.month == 3
    assert set(response.events) == {"2024-03-01"}
    assert [item.country for item in response.events["2024-03-01"]] == ["US", "JP", "CA"]
    assert response.events["2024-03-01"][0].time == "08:30"
    assert response.events["2024-03-01"][1].time == "07:00"
    assert response.events["2024-03-01"][2].time == "09:00"
    assert response.events["2024-03-01"][0].change_percentage == pytest.approx(25.0)
    assert response.events["2024-03-01"][1].change_percentage == pytest.approx(5.0)


def test_build_upcoming_economic_events_reuses_calendar_fields_and_us_priority() -> None:
    events = [
        FMPEconomicEvent(
            event="Canada CPI",
            date=datetime(2024, 3, 2, 14, 0, tzinfo=timezone.utc),
            country="CA",
            currency="CAD",
            actual=49.0,
            previous=50.0,
            estimate=50.0,
            change=-1.0,
            impact="Low",
            change_percentage=None,
        ),
        FMPEconomicEvent(
            event="US Non-Farm Payrolls",
            date=datetime(2024, 3, 2, 13, 30, tzinfo=timezone.utc),
            country="US",
            currency="USD",
            actual=250.0,
            previous=210.0,
            estimate=200.0,
            change=40.0,
            impact="High",
            change_percentage=None,
        ),
        FMPEconomicEvent(
            event="Tokyo CPI",
            # Local Eastern date must be after March 1 + 60d window end (Apr 30) to stay excluded.
            date=datetime(2024, 5, 1, 12, 0, tzinfo=timezone.utc),
            country="JP",
            currency="JPY",
            actual=2.1,
            previous=2.0,
            estimate=2.0,
            change=0.1,
            impact="High",
            change_percentage=None,
        ),
    ]

    response = dashboard._build_upcoming_economic_events(
        events,
        today=datetime(2024, 3, 1, tzinfo=timezone.utc).date(),
        future_days=60,
        limit=10,
    )

    assert [item.country for item in response] == ["US", "CA"]
    assert response[0].date == "2024-03-02"
    assert response[0].currency == "USD"
    assert response[0].impact == "High"
    assert response[0].change == pytest.approx(50.0)
    assert response[0].change_percentage == pytest.approx(25.0)
    assert response[0].time == "08:30"
    assert response[1].time == "09:00"


def test_economic_event_buckets_late_utc_into_prior_local_day() -> None:
    """UTC morning can fall on the previous calendar date in US Eastern."""
    events = [
        FMPEconomicEvent(
            event="Overnight UTC",
            date=datetime(2024, 3, 2, 2, 0, tzinfo=timezone.utc),
            country="US",
            currency="USD",
            actual=None,
            previous=None,
            estimate=None,
            change=None,
            impact="Low",
            change_percentage=None,
        ),
    ]
    response = dashboard._build_calendar_economic_response(events, year=2024, month=3)
    assert "2024-03-01" in response.events
    assert response.events["2024-03-01"][0].time == "21:00"


def test_economic_display_timezone_is_new_york() -> None:
    assert str(ECONOMIC_DISPLAY_TZ) == "America/New_York"
