
"""Cycle 3: Tests for PaymentService, monkeypatching, and external isolation.

Lead Test Engineer: Student C
Lead Implementation Engineer: Student A

Workflow (TDD Ping-Pong):
1. Student C writes failing tests (RED) using PyTest's built-in `monkeypatch` fixture.
2. Git commit: `test(cycle3): add mocked notification and integration payment tests`
3. Student A pulls changes and writes code in `src/campuspay/service.py` to make them pass (GREEN).
4. Git commit: `feat(cycle3): implement PaymentService with resilient error handling`
"""

import pytest
import requests

from campuspay.exceptions import (
    InsufficientFundsError,
    MissingApiKeyError,
    NotificationFailedError,
)
from campuspay.service import PaymentService


# A dummy HTTP response class to simulate requests.post responses in unit tests
class DummyResponse:
    def __init__(self, status_code: int = 200, json_data: dict = None):
        self.status_code = status_code
        self._json_data = json_data or {"status": "ok"}

    def json(self):
        return self._json_data


# ==============================================================================
# Task 3.1: Environment Variable Mocking with monkeypatch.setenv (Student C)
# ==============================================================================

def test_notification_missing_api_key_raises(monkeypatch, empty_repo):
    """Verify that MissingApiKeyError is raised when CAMPUSPAY_API_KEY is not set."""

    monkeypatch.delenv("CAMPUSPAY_API_KEY", raising=False)

    service = PaymentService(empty_repo)

    with pytest.raises(MissingApiKeyError):
        service.send_payment_notification(
            "alice.epita", 1000, "Coffee"
        )


# ==============================================================================
# Task 3.2: HTTP Network Mocking with monkeypatch.setattr (Student C)
# ==============================================================================

def test_notification_success_mocked(monkeypatch, empty_repo):
    """Verify successful notification delivery without real Internet access."""

    monkeypatch.setenv("CAMPUSPAY_API_KEY", "test_secret_key_123")

    def fake_post(url, headers, json, timeout):
        assert "Bearer test_secret_key_123" in headers.get("Authorization", "")
        assert json["student_id"] == "alice.epita"
        assert json["amount_cents"] == 1500
        assert json["message"] == "Cafeteria lunch"
        assert timeout == 5.0

        return DummyResponse(status_code=200)

    monkeypatch.setattr(requests, "post", fake_post)

    service = PaymentService(empty_repo)

    result = service.send_payment_notification(
        "alice.epita", 1500, "Cafeteria lunch"
    )

    assert result is True


def test_notification_network_failure_handled(monkeypatch, empty_repo):
    """Verify that network outages raise NotificationFailedError cleanly."""

    monkeypatch.setenv("CAMPUSPAY_API_KEY", "test_key")

    def fake_failing_post(url, headers, json, timeout):
        raise requests.exceptions.ConnectionError(
            "DNS failure: host unreachable"
        )

    monkeypatch.setattr(requests, "post", fake_failing_post)

    service = PaymentService(empty_repo)

    with pytest.raises(
        NotificationFailedError,
        match="Failed to reach notification gateway"
    ) as exc_info:
        service.send_payment_notification(
            "alice.epita", 1500, "Cafeteria lunch"
        )

    assert isinstance(
        exc_info.value.__cause__,
        requests.exceptions.ConnectionError
    )


def test_notification_http_500_raises(monkeypatch, empty_repo):
    """Verify that HTTP 500 responses raise NotificationFailedError."""

    monkeypatch.setenv("CAMPUSPAY_API_KEY", "test_key")

    monkeypatch.setattr(
        requests,
        "post",
        lambda *a, **k: DummyResponse(status_code=500)
    )

    service = PaymentService(empty_repo)

    with pytest.raises(NotificationFailedError, match="500"):
        service.send_payment_notification(
            "alice.epita", 500, "Coffee"
        )


# ==============================================================================
# Task 3.3: End-to-End Orchestration: pay_with_discount (Student C)
# ==============================================================================

def test_pay_with_discount_success(monkeypatch, funded_repo):
    """Verify Alice receives a 20% discount and notification is triggered."""

    monkeypatch.setenv("CAMPUSPAY_API_KEY", "test_key")

    monkeypatch.setattr(
        requests,
        "post",
        lambda *a, **k: DummyResponse(status_code=200)
    )

    service = PaymentService(funded_repo)

    charged = service.pay_with_discount(
        "alice.epita", 1000, "Algorithms Book"
    )

    assert charged == 800

    assert (
        funded_repo.get_wallet("alice.epita").balance_cents
        == 4200
    )


def test_pay_with_discount_insufficient_funds_raises(
    monkeypatch, funded_repo
):
    """Verify insufficient funds do not cause any balance deduction."""

    monkeypatch.setenv("CAMPUSPAY_API_KEY", "test_key")

    service = PaymentService(funded_repo)

    with pytest.raises(InsufficientFundsError):
        service.pay_with_discount(
            "bob.epita", 5000, "Computer monitor"
        )

    assert (
        funded_repo.get_wallet("bob.epita").balance_cents
        == 2000
    )
