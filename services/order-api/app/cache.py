"""Redis cache wrapper with graceful degradation."""

from __future__ import annotations

import json
import logging
from typing import Any

import redis

from .config import settings
from .metrics import CACHE_HITS, CACHE_MISSES

logger = logging.getLogger("order-api.cache")


class CacheClient:
    def __init__(self, url: str) -> None:
        self._url = url
        self._client: redis.Redis | None = None
        self._memory_cache: dict[str, Any] = {}

    def connect(self) -> None:
        if settings.use_in_memory_fallback:
            return
        try:
            self._client = redis.from_url(
                self._url,
                decode_responses=True,
                socket_timeout=1.0,
                socket_connect_timeout=1.0,
            )
            self._client.ping()
            logger.info("Connected to Redis cache")
        except Exception as exc:
            logger.warning("Redis unavailable (%s); continuing without Redis", exc)
            self._client = None

    def get_json(self, key: str) -> Any | None:
        if settings.use_in_memory_fallback:
            val = self._memory_cache.get(key)
            if val is not None:
                CACHE_HITS.inc()
            else:
                CACHE_MISSES.inc()
            return val
        if self._client is None:
            CACHE_MISSES.inc()
            return None
        try:
            raw = self._client.get(key)
            if raw is None:
                CACHE_MISSES.inc()
                return None
            CACHE_HITS.inc()
            return json.loads(raw)
        except Exception:
            CACHE_MISSES.inc()
            return None

    def set_json(self, key: str, value: Any, ttl_s: int | None = None) -> None:
        ttl = ttl_s or settings.cache_ttl_seconds
        if settings.use_in_memory_fallback:
            self._memory_cache[key] = value
            return
        if self._client is None:
            return
        try:
            self._client.setex(key, ttl, json.dumps(value))
        except Exception:
            pass

    def invalidate(self, key: str) -> None:
        self._memory_cache.pop(key, None)
        if self._client is None:
            return
        try:
            self._client.delete(key)
        except Exception:
            pass

    def ping(self) -> bool:
        if settings.use_in_memory_fallback:
            return True
        if self._client is None:
            return False
        try:
            return bool(self._client.ping())
        except Exception:
            return False


cache = CacheClient(settings.redis_url)
