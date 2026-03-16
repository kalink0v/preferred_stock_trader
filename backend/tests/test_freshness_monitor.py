from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from jobs import monitor_data_freshness as monitor
from services.data_freshness import FreshnessCheck, FreshnessReport


def _report(*checks: FreshnessCheck) -> FreshnessReport:
    return FreshnessReport(
        checked_at=datetime(2026, 3, 16, 12, 0, tzinfo=timezone.utc),
        is_market_hours=True,
        checks=list(checks),
    )


def _check(source: str, is_fresh: bool, last_updated: datetime | None = None) -> FreshnessCheck:
    return FreshnessCheck(
        source=source,
        is_fresh=is_fresh,
        last_updated=last_updated,
        threshold_description="threshold",
        staleness_seconds=None if is_fresh else 1200,
        details="details",
    )


@pytest.mark.asyncio
async def test_monitor_skips_alert_when_all_sources_fresh(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _fake_check():
        return _report(_check("prices", True), _check("news", True))

    sent: list[tuple[str, str]] = []

    async def _fake_send_alert(title: str, message: str, *, level: str = "warning") -> None:
        sent.append((title, message))

    monkeypatch.setattr(monitor, "check_data_freshness", _fake_check)
    monkeypatch.setattr(monitor, "send_alert", _fake_send_alert)
    monitor._last_alert_times.clear()

    await monitor.run_freshness_monitor()

    assert sent == []


@pytest.mark.asyncio
async def test_monitor_sends_alert_for_single_stale_source(monkeypatch: pytest.MonkeyPatch) -> None:
    stale_time = datetime(2026, 3, 16, 11, 0, tzinfo=timezone.utc)

    async def _fake_check():
        return _report(_check("prices", False, stale_time), _check("news", True))

    sent: list[tuple[str, str]] = []

    async def _fake_send_alert(title: str, message: str, *, level: str = "warning") -> None:
        sent.append((title, message))

    monkeypatch.setattr(monitor, "check_data_freshness", _fake_check)
    monkeypatch.setattr(monitor, "send_alert", _fake_send_alert)
    monitor._last_alert_times.clear()

    await monitor.run_freshness_monitor()

    assert len(sent) == 1
    assert "Stale Data Alert" in sent[0][0]
    assert "prices" in sent[0][1]


@pytest.mark.asyncio
async def test_monitor_sends_single_alert_with_multiple_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime(2026, 3, 16, 12, 0, tzinfo=timezone.utc)

    async def _fake_check():
        return _report(
            _check("prices", False, now - timedelta(hours=1)),
            _check("benchmark_rates", False, now - timedelta(days=2)),
        )

    sent: list[tuple[str, str]] = []

    async def _fake_send_alert(title: str, message: str, *, level: str = "warning") -> None:
        sent.append((title, message))

    monkeypatch.setattr(monitor, "check_data_freshness", _fake_check)
    monkeypatch.setattr(monitor, "send_alert", _fake_send_alert)
    monitor._last_alert_times.clear()

    await monitor.run_freshness_monitor()

    assert len(sent) == 1
    assert "prices" in sent[0][1]
    assert "benchmark_rates" in sent[0][1]


@pytest.mark.asyncio
async def test_monitor_rate_limits_repeated_alerts_within_30_minutes(monkeypatch: pytest.MonkeyPatch) -> None:
    stale_time = datetime(2026, 3, 16, 11, 0, tzinfo=timezone.utc)
    current = datetime(2026, 3, 16, 12, 0, tzinfo=timezone.utc)

    async def _fake_check():
        return _report(_check("prices", False, stale_time))

    sent: list[tuple[str, str]] = []

    async def _fake_send_alert(title: str, message: str, *, level: str = "warning") -> None:
        sent.append((title, message))

    monkeypatch.setattr(monitor, "check_data_freshness", _fake_check)
    monkeypatch.setattr(monitor, "send_alert", _fake_send_alert)
    monitor._last_alert_times.clear()

    monkeypatch.setattr(monitor, "_utcnow", lambda: current)
    await monitor.run_freshness_monitor()

    monkeypatch.setattr(monitor, "_utcnow", lambda: current + timedelta(minutes=10))
    await monitor.run_freshness_monitor()

    assert len(sent) == 1


@pytest.mark.asyncio
async def test_monitor_allows_alert_again_after_30_minutes(monkeypatch: pytest.MonkeyPatch) -> None:
    stale_time = datetime(2026, 3, 16, 11, 0, tzinfo=timezone.utc)
    current = datetime(2026, 3, 16, 12, 0, tzinfo=timezone.utc)

    async def _fake_check():
        return _report(_check("prices", False, stale_time))

    sent: list[tuple[str, str]] = []

    async def _fake_send_alert(title: str, message: str, *, level: str = "warning") -> None:
        sent.append((title, message))

    monkeypatch.setattr(monitor, "check_data_freshness", _fake_check)
    monkeypatch.setattr(monitor, "send_alert", _fake_send_alert)
    monitor._last_alert_times.clear()

    monkeypatch.setattr(monitor, "_utcnow", lambda: current)
    await monitor.run_freshness_monitor()

    monkeypatch.setattr(monitor, "_utcnow", lambda: current + timedelta(minutes=31))
    await monitor.run_freshness_monitor()

    assert len(sent) == 2
