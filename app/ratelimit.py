"""Simple in-memory, per-IP sliding-window rate limiter.

Limits: counts reset on restart and are not shared between instances.
Fine for one Render instance; with several instances this would move to Redis.
"""

import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

# Render sets RENDER=true. Render sits behind Cloudflare, and request.client.host is the proxy.
# X-Forwarded-For is NOT safe there: Render passes the client's own value through (bypass found
# in #19). Cloudflare always overwrites CF-Connecting-IP with the real client IP, so prefer it.
TRUST_PROXY = bool(os.getenv("RENDER"))


def client_ip(request: Request) -> str:
    if TRUST_PROXY:
        cf_ip = request.headers.get("cf-connecting-ip")
        if cf_ip:
            return cf_ip.strip()
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def proxy_debug(request: Request) -> dict:
    """What the server sees, so we can verify client_ip() on a real deployment."""
    return {
        "trust_proxy": TRUST_PROXY,
        "client_host": request.client.host if request.client else None,
        "x_forwarded_for": request.headers.get("x-forwarded-for"),
        "cf_connecting_ip": request.headers.get("cf-connecting-ip"),
        "true_client_ip": request.headers.get("true-client-ip"),
        "rate_limit_key": client_ip(request),
    }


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

    def _forget_idle(self, now: float) -> None:
        # Drop IPs with no recent hits so memory doesn't grow forever (#19).
        if len(self._hits) < 1000:
            return
        cutoff = now - self.window
        for key in [k for k, hits in self._hits.items() if not hits or hits[-1] <= cutoff]:
            del self._hits[key]

    def __call__(self, request: Request) -> None:
        """FastAPI dependency: raises 429 when the caller is over the limit."""
        if not self.enabled:
            return
        key = client_ip(request)
        now = time.monotonic()
        with self._lock:
            self._forget_idle(now)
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
