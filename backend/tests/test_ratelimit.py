"""Phase 9 unit tests for the sliding-window limiter (no network, fake clock)."""

from __future__ import annotations

from app.core.ratelimit import SlidingWindowLimiter


class Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_allows_up_to_the_limit_then_blocks():
    clock = Clock()
    limiter = SlidingWindowLimiter(2, window_seconds=60, clock=clock)

    assert limiter.allow("1.2.3.4") is True
    assert limiter.allow("1.2.3.4") is True
    assert limiter.allow("1.2.3.4") is False


def test_window_slides_and_frees_capacity():
    clock = Clock()
    limiter = SlidingWindowLimiter(1, window_seconds=60, clock=clock)

    assert limiter.allow("a") is True
    clock.advance(59)
    assert limiter.allow("a") is False
    clock.advance(2)  # 61 s after the first request
    assert limiter.allow("a") is True


def test_clients_are_independent():
    limiter = SlidingWindowLimiter(1, clock=Clock())

    assert limiter.allow("a") is True
    assert limiter.allow("b") is True
    assert limiter.allow("a") is False


def test_retry_after_counts_down_to_window_expiry():
    clock = Clock()
    limiter = SlidingWindowLimiter(1, window_seconds=60, clock=clock)
    limiter.allow("a")

    clock.advance(20)
    assert limiter.retry_after("a") == 40
    clock.advance(45)
    assert limiter.retry_after("a") == 0


def test_retry_after_for_unknown_client_is_zero():
    limiter = SlidingWindowLimiter(1, clock=Clock())
    assert limiter.retry_after("nobody") == 0


def test_zero_limit_disables_the_limiter():
    limiter = SlidingWindowLimiter(0, clock=Clock())
    assert limiter.enabled is False
    assert all(limiter.allow("a") for _ in range(20))
    assert limiter.retry_after("a") == 0


def test_reset_clears_every_client():
    limiter = SlidingWindowLimiter(1, clock=Clock())
    limiter.allow("a")
    assert limiter.allow("a") is False
    limiter.reset()
    assert limiter.allow("a") is True
