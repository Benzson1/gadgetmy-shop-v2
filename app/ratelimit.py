"""Simple in-memory, per-IP sliding-window rate limiter.

Limits: counts reset on restart and are not shared between instances.
Fine for one Render instance; with several instances this would move to Redis.
"""

import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

# Render sets RENDER=true. Behind its proxy, request.client.host is the proxy,
# so we use the LAST X-Forwarded-For entry (added by the proxy, not the client).
TRUST_PROXY = bool(os.getenv("RENDER"))


def client_ip(request: Request) -> str:
    if TRUST_PROXY:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


class RateLimiter:
    def __init__(self, name: str, limit: int, window_seconds: int):
        self.name = name
        self.limit = limit
        self.window = window_seconds
        self.enabled = True
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def __call__(self, request: Request) -> None:
        """FastAPI dependency: raises 429 when the caller is over the limit."""
        if not self.enabled:
            return
        key = client_ip(request)
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                retry_after = int(hits[0] + self.window - now) + 1
                raise HTTPException(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    f"Too many {self.name} attempts, try again in {retry_after}s",
                    headers={"Retry-After": str(retry_after)},
                )
            hits.append(now)


login_limiter = RateLimiter("login", limit=5, window_seconds=60)
order_limiter = RateLimiter("order", limit=10, window_seconds=60)
ALL_LIMITERS = (login_limiter, order_limiter)
