"""Small in-memory sliding-window rate limiter.

Good for a single process. For multiple replicas, back it with Redis
(see docs/ARCHITECTURE.md).
"""
from __future__ import annotations

import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def hit(self, key: str) -> bool:
        """Register a hit; return True if allowed, False if over the limit."""
        now = time.monotonic()
        bucket = self._hits[key]
        while bucket and now - bucket[0] > self.window:
            bucket.popleft()
        if len(bucket) >= self.limit:
            return False
        bucket.append(now)
        if len(self._hits) > 50_000:  # bound memory
            self._gc(now)
        return True

    def _gc(self, now: float) -> None:
        for key in [k for k, b in self._hits.items() if not b or now - b[-1] > self.window]:
            del self._hits[key]
