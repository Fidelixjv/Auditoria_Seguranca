"""Cache em memória com TTL, seguro para uso concorrente."""

from __future__ import annotations

import threading
import time
from typing import Any


class TTLCache:
    def __init__(self, ttl_seconds: int = 60, max_size: int = 128) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_size = max_size
        self._values: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        now = time.monotonic()
        with self._lock:
            entry = self._values.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if expires_at <= now:
                self._values.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._values) >= self.max_size:
                # Remove o item mais antigo por expiração.
                oldest = min(self._values.items(), key=lambda item: item[1][0])
                self._values.pop(oldest[0], None)
            self._values[key] = (now + self.ttl_seconds, value)

    def clear(self) -> None:
        with self._lock:
            self._values.clear()


dashboard_cache = TTLCache(ttl_seconds=60)
logs_cache = TTLCache(ttl_seconds=30, max_size=256)
audit_cache = TTLCache(ttl_seconds=60, max_size=64)


def clear_all_caches() -> None:
    dashboard_cache.clear()
    logs_cache.clear()
    audit_cache.clear()
