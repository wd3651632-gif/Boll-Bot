"""
In-memory deduplication cache for alerts.

Key convention used by the scanner:
    "{SYMBOL}-{YYYY}-{MM}-{DD}-{HH}"
e.g.  "BTCUSDT-2026-05-09-13"

Keys older than the TTL are evicted lazily on each lookup.
"""

from __future__ import annotations

import time
from threading import Lock

from config import ALERT_CACHE_TTL_SECONDS


class AlertCache:
    def __init__(self, ttl_seconds: int = ALERT_CACHE_TTL_SECONDS) -> None:
        self.ttl = ttl_seconds
        self._store: dict[str, float] = {}
        self._lock = Lock()

    def has(self, key: str) -> bool:
        with self._lock:
            self._cleanup()
            return key in self._store

    def add(self, key: str) -> None:
        with self._lock:
            self._store[key] = time.time()

    def __len__(self) -> int:
        with self._lock:
            return len(self._store)

    def _cleanup(self) -> None:
        cutoff = time.time() - self.ttl
        expired = [k for k, ts in self._store.items() if ts < cutoff]
        for k in expired:
            del self._store[k]
