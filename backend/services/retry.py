from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

T = TypeVar("T")


class TransientAPIError(RuntimeError):
    """Marker error for transient API failures that can be retried."""


async def with_retries(
    coro_func: Callable[..., Awaitable[T]],
    *args: Any,
    max_retries: int = 3,
    backoff_delays: list[float] | None = None,
    retryable_exceptions: tuple[type[Exception], ...] = (Exception,),
    on_retry: Callable[[int, Exception], None] | None = None,
    **kwargs: Any,
) -> T:
    """
    Execute an async callable with retry logic.

    max_retries is the number of retries after the initial attempt.
    """
    retries = max(0, int(max_retries))
    delays = backoff_delays if backoff_delays is not None else [2.0, 5.0, 10.0]
    if not delays:
        delays = [0.0]

    for attempt in range(retries + 1):
        try:
            return await coro_func(*args, **kwargs)
        except retryable_exceptions as exc:
            if attempt >= retries:
                raise
            retry_num = attempt + 1
            if on_retry is not None:
                on_retry(retry_num, exc)
            delay = delays[attempt] if attempt < len(delays) else delays[-1]
            await asyncio.sleep(max(0.0, float(delay)))

    raise RuntimeError("Unreachable retry state")


def retry_sync(
    func: Callable[..., T],
    *args: Any,
    max_retries: int = 3,
    backoff_delays: list[float] | None = None,
    retryable_exceptions: tuple[type[Exception], ...] = (Exception,),
    on_retry: Callable[[int, Exception], None] | None = None,
    **kwargs: Any,
) -> T:
    """Synchronous retry wrapper for blocking calls."""
    retries = max(0, int(max_retries))
    delays = backoff_delays if backoff_delays is not None else [2.0, 5.0, 10.0]
    if not delays:
        delays = [0.0]

    for attempt in range(retries + 1):
        try:
            return func(*args, **kwargs)
        except retryable_exceptions as exc:
            if attempt >= retries:
                raise
            retry_num = attempt + 1
            if on_retry is not None:
                on_retry(retry_num, exc)
            delay = delays[attempt] if attempt < len(delays) else delays[-1]
            time.sleep(max(0.0, float(delay)))

    raise RuntimeError("Unreachable retry state")


def retryable(
    max_retries: int = 3,
    backoff_delays: list[float] | None = None,
    retryable_exceptions: tuple[type[Exception], ...] = (Exception,),
) -> Callable[[Callable[..., Awaitable[T]]], Callable[..., Awaitable[T]]]:
    """Decorator that adds retry logic to an async function."""

    def decorator(func: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
        async def wrapped(*args: Any, **kwargs: Any) -> T:
            return await with_retries(
                func,
                *args,
                max_retries=max_retries,
                backoff_delays=backoff_delays,
                retryable_exceptions=retryable_exceptions,
                **kwargs,
            )

        return wrapped

    return decorator
