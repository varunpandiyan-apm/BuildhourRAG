"""Phase 9 integration tests: the limiter is wired into POST /api/chat only."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


@pytest.fixture
def limiter():
    """Shrink the live limiter for the test, then restore it exactly."""
    live = app.state.rate_limiter
    original = live.limit
    live.limit = 2
    live.reset()
    try:
        yield live
    finally:
        live.limit = original
        live.reset()


def test_chat_returns_429_after_the_limit(limiter):
    payload = {"message": "Should I buy HDFC Mid Cap Fund?"}

    first = client.post("/api/chat", json=payload)
    second = client.post("/api/chat", json=payload)
    third = client.post("/api/chat", json=payload)

    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 429
    assert third.json()["detail"].startswith("Rate limit exceeded")
    retry_after = int(third.headers["Retry-After"])
    assert 1 <= retry_after <= 60


def test_health_is_never_rate_limited(limiter):
    for _ in range(6):
        assert client.get("/api/health").status_code == 200


def test_limit_zero_disables_enforcement(limiter):
    limiter.limit = 0
    payload = {"message": "Should I buy HDFC Mid Cap Fund?"}
    for _ in range(5):
        assert client.post("/api/chat", json=payload).status_code == 200


def test_429_keeps_cors_headers(limiter):
    payload = {"message": "Should I buy HDFC Mid Cap Fund?"}
    headers = {"Origin": "http://localhost:3000"}

    assert client.post("/api/chat", json=payload, headers=headers).status_code == 200
    assert client.post("/api/chat", json=payload, headers=headers).status_code == 200
    third = client.post("/api/chat", json=payload, headers=headers)

    assert third.status_code == 429
    assert third.headers["access-control-allow-origin"] == "http://localhost:3000"
    exposed = third.headers["access-control-expose-headers"].lower()
    assert "retry-after" in exposed


def test_x_forwarded_for_is_the_bucket(limiter):
    payload = {"message": "Should I buy HDFC Mid Cap Fund?"}

    assert (
        client.post(
            "/api/chat", json=payload, headers={"X-Forwarded-For": "203.0.113.7"}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/chat", json=payload, headers={"X-Forwarded-For": "203.0.113.7"}
        ).status_code
        == 200
    )
    # A different proxy client still has capacity.
    assert (
        client.post(
            "/api/chat", json=payload, headers={"X-Forwarded-For": "203.0.113.8"}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/chat", json=payload, headers={"X-Forwarded-For": "203.0.113.7"}
        ).status_code
        == 429
    )
