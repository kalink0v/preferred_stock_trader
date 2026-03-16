from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest

from services import health


class _FakeConnection:
    def __init__(self, *, should_fail: bool = False, sleep_seconds: float = 0.0):
        self.should_fail = should_fail
        self.sleep_seconds = sleep_seconds

    async def execute(self, _stmt):
        if self.sleep_seconds:
            await asyncio.sleep(self.sleep_seconds)
        if self.should_fail:
            raise Exception("connection refused")
        return object()


class _FakeConnectContext:
    def __init__(self, connection: _FakeConnection, *, enter_error: Exception | None = None):
        self.connection = connection
        self.enter_error = enter_error

    async def __aenter__(self):
        if self.enter_error is not None:
            raise self.enter_error
        return self.connection

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _FakeEngine:
    def __init__(self, *, should_fail: bool = False, sleep_seconds: float = 0.0):
        self.should_fail = should_fail
        self.sleep_seconds = sleep_seconds

    def connect(self):
        return _FakeConnectContext(
            _FakeConnection(should_fail=self.should_fail, sleep_seconds=self.sleep_seconds),
            enter_error=Exception("connection refused") if self.should_fail else None,
        )


class _FakeRedisClient:
    def __init__(self, *, should_fail: bool = False):
        self.should_fail = should_fail

    def ping(self):
        if self.should_fail:
            raise Exception("connection refused")
        return True


def _set_cache_client(monkeypatch: pytest.MonkeyPatch, client):
    fake_cache = SimpleNamespace(client=client)
    monkeypatch.setattr(health, "get_api_cache", lambda: fake_cache)


@pytest.mark.asyncio
async def test_health_check_healthy_when_postgres_and_redis_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health, "engine", _FakeEngine())
    _set_cache_client(monkeypatch, _FakeRedisClient())

    result = await health.check_health()

    assert result == {"status": "healthy", "postgres": "ok", "redis": "ok"}


@pytest.mark.asyncio
async def test_health_check_degraded_when_postgres_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health, "engine", _FakeEngine(should_fail=True))
    _set_cache_client(monkeypatch, _FakeRedisClient())

    result = await health.check_health()

    assert result["status"] == "degraded"
    assert result["postgres"] == "error"
    assert result["redis"] == "ok"
    assert "connection refused" in result["details"]


@pytest.mark.asyncio
async def test_health_check_degraded_when_redis_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health, "engine", _FakeEngine())
    _set_cache_client(monkeypatch, _FakeRedisClient(should_fail=True))

    result = await health.check_health()

    assert result["status"] == "degraded"
    assert result["postgres"] == "ok"
    assert result["redis"] == "error"
    assert "connection refused" in result["details"]


@pytest.mark.asyncio
async def test_health_check_degraded_when_both_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health, "engine", _FakeEngine(should_fail=True))
    _set_cache_client(monkeypatch, _FakeRedisClient(should_fail=True))

    result = await health.check_health()

    assert result["status"] == "degraded"
    assert result["postgres"] == "error"
    assert result["redis"] == "error"
    assert "postgres" in result["details"].lower()
    assert "redis" in result["details"].lower()


@pytest.mark.asyncio
async def test_health_check_times_out_slow_postgres(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health, "engine", _FakeEngine(sleep_seconds=10.0))
    _set_cache_client(monkeypatch, _FakeRedisClient())

    started = time.perf_counter()
    result = await health.check_health()
    elapsed = time.perf_counter() - started

    assert elapsed < 6.0
    assert result["status"] == "degraded"
    assert result["postgres"] == "error"
