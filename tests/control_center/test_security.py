"""Owner identity, CSRF, security headers and fail-closed configuration (spec 7.1, 7.6)."""

import pytest
from fastapi.testclient import TestClient

from control_center.app import create_app
from control_center.config import ConfigError, load_config
from tests.control_center.conftest import make_config

OWNER = "owner@example.com"


@pytest.fixture
def tailnet_client() -> TestClient:
    """A client against an app that requires the Owner's Tailscale login."""
    return TestClient(create_app(make_config(dev_identity=False, owner_login=OWNER)))


def test_requests_without_the_owner_login_are_refused(tailnet_client: TestClient) -> None:
    """Spec 7.1: only the Owner's Tailscale identity gets an answer."""
    assert tailnet_client.get("/api/v1/today").status_code == 403
    stranger = {"Tailscale-User-Login": "someone@example.com"}
    assert tailnet_client.get("/api/v1/today", headers=stranger).status_code == 403
    assert (
        tailnet_client.get("/api/v1/today", headers={"Tailscale-User-Login": OWNER}).status_code
        == 200
    )


def test_state_changes_need_the_csrf_token(client: TestClient) -> None:
    """Spec 7.6: every state-changing request carries the CSRF token."""
    del client.headers["X-CSRF-Token"]
    assert client.post("/api/v1/platform/stop").status_code == 403

    client.headers["X-CSRF-Token"] = "wrong"
    assert client.post("/api/v1/platform/stop").status_code == 403


def test_every_response_carries_the_strict_policy(client: TestClient) -> None:
    """Spec 7.6: every response sets the strict content security policy."""
    headers = client.get("/api/v1/today").headers

    assert "script-src 'self'" in headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    # Brain's own page may record for Chat; an embedded page may not.
    assert "microphone=(self)" in headers["Permissions-Policy"]
    assert "camera=()" in headers["Permissions-Policy"]
    assert headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize(
    "env",
    [
        {"BRAIN_BACKENDS": "real", "BRAIN_DEV_IDENTITY": "1"},
        {"BRAIN_DEV_IDENTITY": "1", "BRAIN_HOST": "0.0.0.0"},  # binding beyond loopback
        {},  # neither a dev identity nor an Owner login
    ],
)
def test_unsafe_configuration_stops_start_up(env: dict[str, str]) -> None:
    """Spec 7.6: Brain fails closed when its configuration is unsafe."""
    with pytest.raises(ConfigError):
        load_config(env)


def test_health_answers_without_identity(tailnet_client: TestClient) -> None:
    """Spec 7.6: the health check answers without an identity so the watchdog can reach it."""
    body = tailnet_client.get("/health").json()

    assert body["status"] == "ok"
    assert body["checks"][0]["name"] == "backends"


def test_a_non_ascii_login_is_refused_not_an_error(tailnet_client: TestClient) -> None:
    """Spec 7.1 principle 6: any login that is not the Owner's gets 403, never a server error."""
    answer = tailnet_client.get(
        "/api/v1/today", headers={"Tailscale-User-Login": "dänny@example".encode()}
    )

    assert answer.status_code == 403


def test_an_expired_session_says_so_in_a_code_the_front_end_can_retry_on(
    client: TestClient,
) -> None:
    """Spec 7.1 principle 6: a stale CSRF token gets "session_expired", distinct from a step-up."""
    answer = client.post("/api/v1/platform/stop", headers={"X-CSRF-Token": "from-before-a-restart"})

    assert answer.status_code == 403
    assert answer.json()["error"] == "session_expired"


def test_a_non_ascii_owner_login_is_recognised() -> None:
    """Spec 7.1: the Owner's login matches even when it is not ASCII (headers arrive as bytes)."""
    owner = "dänny@example.com"
    client = TestClient(create_app(make_config(dev_identity=False, owner_login=owner)))

    answer = client.get("/api/v1/today", headers={"Tailscale-User-Login": owner.encode()})

    assert answer.status_code == 200
