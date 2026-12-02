"""Phase 9 — in-process rate limiting for the public chat endpoint.

A single-process demo does not need Redis. Each client IP gets a sliding window
of ``RATE_LIMIT_PER_MIN`` requests per minute. ``0`` disables the limiter.

Two honest limitations, documented in ``docs/deployment.md``:

* State is per worker. With multiple uvicorn workers or replicas the effective
  limit is ``limit × workers``; use a shared store if that matters.
* ``X-Forwarded-For`` is trusted so the limit works behind Render/Vercel. Only
  trust it when the app is actually behind a proxy you control.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


class SlidingWindowLimiter:
    """Thread-safe sliding-window counter keyed by client identifier."""

    def __init__(
        self,
        limit: int,
        window_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._clock = clock
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return self.limit > 0

    def _prune(self, events: deque[float], now: float) -> None:
        cutoff = now - self.window_seconds
        while events and events[0] <= cutoff:
            events.popleft()

    def allow(self, key: str) -> bool:
        if not self.enabled:
            return True
        now = self._clock()
        with self._lock:
            events = self._events.setdefault(key, deque())
            self._prune(events, now)
            if len(events) >= self.limit:
                return False
            events.append(now)
            return True

    def retry_after(self, key: str) -> int:
        """Seconds until the oldest request leaves the window (0 if not limited)."""
        if not self.enabled:
            return 0
        now = self._clock()
        with self._lock:
            events = self._events.get(key)
            if not events:
                return 0
            self._prune(events, now)
            if len(events) < self.limit:
                return 0
            return max(1, math.ceil(self.window_seconds - (now - events[0])))

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


def client_key(request: Request) -> str:
    """Proxy-aware client identifier for the rate-limit window."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first = forwarded.split(",", 1)[0].strip()
        if first:
            return first
    return request.client.host if request.client else "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Apply the limiter to ``POST /api/chat`` only; health probes stay free."""

    def __init__(self, app, limiter: SlidingWindowLimiter, path: str = "/api/chat"):
        super().__init__(app)
        self.limiter = limiter
        self.path = path

    async def dispatch(self, request: Request, call_next):
        if (
            self.limiter.enabled
            and request.method == "POST"
            and request.url.path.rstrip("/") == self.path
        ):
            key = client_key(request)
            if not self.limiter.allow(key):
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Rate limit exceeded. Please wait a moment and retry."
                    },
                    headers={"Retry-After": str(self.limiter.retry_after(key))},
                )
        return await call_next(request)
