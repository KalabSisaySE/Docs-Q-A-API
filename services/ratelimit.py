"""Fixed-window rate limiting on top of Django's cache.

LocMemCache is per-process, which is right for a single Render instance. With
several workers, point CACHES at Redis and this keeps working unchanged.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from django.core.cache import cache


@dataclass(frozen=True)
class RateLimit:
    limit: int
    window: int

    @classmethod
    def parse(cls, spec: str) -> RateLimit:
        """Parse "<requests>/<seconds>", e.g. "20/60"."""
        count, _, seconds = spec.partition("/")
        return cls(limit=int(count), window=int(seconds or 60))


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    remaining: int
    retry_after: int


def hit(scope: str, key: str, rule: RateLimit) -> RateLimitResult:
    """Count one request for `key` and report whether it is within the limit."""
    now = int(time.time())
    window_start = now - now % rule.window
    cache_key = f"rl:{scope}:{key}:{window_start}"
    cache.add(cache_key, 0, timeout=rule.window + 1)
    try:
        count = cache.incr(cache_key)
    except ValueError:  # expired between add() and incr()
        cache.set(cache_key, 1, timeout=rule.window + 1)
        count = 1
    retry_after = window_start + rule.window - now
    return RateLimitResult(
        allowed=count <= rule.limit,
        remaining=max(rule.limit - count, 0),
        retry_after=max(retry_after, 1),
    )
