from __future__ import annotations

import asyncio
from typing import Any

from sqlalchemy import text

from database import engine
from services.api_cache import get_api_cache


HEALTH_CHECK_TIMEOUT_SECONDS = 5.0


async def _check_postgres() -> tuple[str, str | None]:
    async def _probe() -> None:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    try:
        await asyncio.wait_for(_probe(), timeout=HEALTH_CHECK_TIMEOUT_SECONDS)
        return "ok", None
    except Exception as exc:
        return "error", f"postgres: {exc}"


async def _check_redis() -> tuple[str, str | None]:
    cache = get_api_cache()
    client = getattr(cache, "client", None)

    # Redis is optional in local/test scenarios where dependency may be absent.
    if client is None:
        return "ok", None

    try:
        await asyncio.wait_for(asyncio.to_thread(client.ping), timeout=HEALTH_CHECK_TIMEOUT_SECONDS)
        return "ok", None
    except Exception as exc:
        return "error", f"redis: {exc}"


async def check_health() -> dict[str, Any]:
    (postgres_status, postgres_detail), (redis_status, redis_detail) = await asyncio.gather(
        _check_postgres(),
        _check_redis(),
    )

    result: dict[str, Any] = {
        "status": "healthy" if postgres_status == "ok" and redis_status == "ok" else "degraded",
        "postgres": postgres_status,
        "redis": redis_status,
    }

    if result["status"] != "healthy":
        details = [detail for detail in (postgres_detail, redis_detail) if detail]
        result["details"] = "; ".join(details) if details else "health dependency check failed"

    return result
