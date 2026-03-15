from __future__ import annotations

import asyncio

import pytest

from services.retry import with_retries


@pytest.mark.asyncio
async def test_with_retries_success_on_first_call() -> None:
    calls = 0

    async def _ok() -> str:
        nonlocal calls
        calls += 1
        return "done"

    result = await with_retries(_ok, max_retries=3)

    assert result == "done"
    assert calls == 1


@pytest.mark.asyncio
async def test_with_retries_succeeds_after_one_retry() -> None:
    calls = 0

    async def _flaky() -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ValueError("temporary")
        return "ok"

    result = await with_retries(
        _flaky,
        max_retries=3,
        backoff_delays=[0.0],
        retryable_exceptions=(ValueError,),
    )

    assert result == "ok"
    assert calls == 2


@pytest.mark.asyncio
async def test_with_retries_raises_after_exhaustion() -> None:
    calls = 0

    async def _always_fails() -> None:
        nonlocal calls
        calls += 1
        raise ValueError("still failing")

    with pytest.raises(ValueError, match="still failing"):
        await with_retries(
            _always_fails,
            max_retries=2,
            backoff_delays=[0.0, 0.0],
            retryable_exceptions=(ValueError,),
        )

    assert calls == 3


@pytest.mark.asyncio
async def test_with_retries_calls_on_retry_with_attempt_and_exception() -> None:
    calls = 0
    seen: list[tuple[int, str]] = []

    def _on_retry(attempt: int, exc: Exception) -> None:
        seen.append((attempt, str(exc)))

    async def _flaky() -> str:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise ValueError(f"fail-{calls}")
        return "ok"

    result = await with_retries(
        _flaky,
        max_retries=3,
        backoff_delays=[0.0],
        retryable_exceptions=(ValueError,),
        on_retry=_on_retry,
    )

    assert result == "ok"
    assert seen == [(1, "fail-1"), (2, "fail-2")]


@pytest.mark.asyncio
async def test_with_retries_reuses_last_backoff_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    observed_delays: list[float] = []

    async def _fake_sleep(delay: float) -> None:
        observed_delays.append(delay)

    monkeypatch.setattr(asyncio, "sleep", _fake_sleep)

    calls = 0

    async def _always_fails() -> None:
        nonlocal calls
        calls += 1
        raise ValueError("nope")

    with pytest.raises(ValueError):
        await with_retries(
            _always_fails,
            max_retries=3,
            backoff_delays=[0.1, 0.2],
            retryable_exceptions=(ValueError,),
        )

    assert observed_delays == [0.1, 0.2, 0.2]
    assert calls == 4


@pytest.mark.asyncio
async def test_with_retries_non_retryable_exception_raises_immediately() -> None:
    calls = 0

    async def _fails() -> None:
        nonlocal calls
        calls += 1
        raise RuntimeError("fatal")

    with pytest.raises(RuntimeError, match="fatal"):
        await with_retries(
            _fails,
            max_retries=3,
            backoff_delays=[0.0],
            retryable_exceptions=(ValueError,),
        )

    assert calls == 1
