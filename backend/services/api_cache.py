"""
Shared Redis cache helpers for API response caching.
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any
from config import settings


try:
    import redis  # type: ignore
except ImportError:  # pragma: no cover - dependency is optional at runtime
    redis = None


logger = logging.getLogger(__name__)

DEFAULT_REDIS_URL = "redis://localhost:6379/0"
SECURITIES_LIST_PREFIX = "api:securities:list"
SECURITY_DETAIL_PREFIX = "api:securities:detail"


class APICache:
    def __init__(self, client: Any | None = None, redis_url: str | None = None) -> None:
        self.client = client
        self.redis_url = (redis_url or settings.redis_url or DEFAULT_REDIS_URL).strip()
        self._error_logged = False

        if self.client is None and redis is not None:
            try:
                self.client = redis.from_url(self.redis_url, decode_responses=True)
            except Exception:
                self.client = None
                self._log_error("Failed to initialize Redis API cache client.")

    def get_json(self, key: str) -> dict[str, Any] | list[Any] | None:
        if self.client is None:
            return None
        try:
            raw = self.client.get(key)
            if not raw:
                return None
            return json.loads(raw)
        except Exception:
            self._log_error("Failed to read API cache key '%s'.", key)
            return None

    def set_json(self, key: str, payload: Any, ttl_seconds: int) -> bool:
        if self.client is None or ttl_seconds <= 0:
            return False
        try:
            self.client.setex(key, ttl_seconds, json.dumps(payload, separators=(",", ":"), default=str))
            self._error_logged = False
            return True
        except Exception:
            self._log_error("Failed to write API cache key '%s'.", key)
            return False

    def delete_keys(self, keys: list[str]) -> int:
        if self.client is None or not keys:
            return 0
        try:
            deleted = self.client.delete(*keys)
            self._error_logged = False
            return int(deleted or 0)
        except Exception:
            self._log_error("Failed to delete explicit API cache keys.")
            return 0

    def delete_pattern(self, pattern: str) -> int:
        if self.client is None:
            return 0
        try:
            keys = list(self.client.scan_iter(match=pattern))
            if not keys:
                self._error_logged = False
                return 0
            deleted = self.client.delete(*keys)
            self._error_logged = False
            return int(deleted or 0)
        except Exception:
            self._log_error("Failed to delete API cache pattern '%s'.", pattern)
            return 0

    def _log_error(self, message: str, *args: Any) -> None:
        if self._error_logged:
            return
        logger.warning(message, *args)
        self._error_logged = True


_default_cache: APICache | None = None


def get_api_cache() -> APICache:
    global _default_cache
    if _default_cache is None:
        _default_cache = APICache()
    return _default_cache


def hash_cache_params(params: dict[str, Any]) -> str:
    payload = json.dumps(params, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def securities_list_cache_key(params: dict[str, Any]) -> str:
    return f"{SECURITIES_LIST_PREFIX}:{hash_cache_params(params)}"


def security_detail_cache_key(symbol: str) -> str:
    return f"{SECURITY_DETAIL_PREFIX}:{symbol.strip().upper()}"


def invalidate_securities_cache(symbols: list[str] | None = None) -> int:
    cache = get_api_cache()
    deleted = cache.delete_pattern(f"{SECURITIES_LIST_PREFIX}:*")

    normalized_symbols = sorted({s.strip().upper() for s in (symbols or []) if s and s.strip()})
    if normalized_symbols:
        deleted += cache.delete_keys([security_detail_cache_key(symbol) for symbol in normalized_symbols])
    else:
        deleted += cache.delete_pattern(f"{SECURITY_DETAIL_PREFIX}:*")

    return deleted


def reset_api_cache_for_tests() -> None:
    global _default_cache
    _default_cache = None
