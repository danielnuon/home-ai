"""Factory requests: route tests on the mock backends."""

import dataclasses
import hashlib
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from control_center.app import create_app
from control_center.backends.mock.requests import MOCK_REQUIREMENTS
from tests.control_center.conftest import empty_vault_service, make_config

API = "/api/v1"
OWNER = {"Tailscale-User-Login": "owner@example.com"}


@pytest.fixture
def live(tmp_path: Path) -> Iterator[TestClient]:
    """Brain with live data and an empty vault service, signed in as the Owner with a session."""
    with empty_vault_service(tmp_path / "vault") as vault_socket:
        config = dataclasses.replace(
            make_config(dev_identity=False, owner_login="owner@example.com"),
            data="live",
            vault_socket=vault_socket,
            queue_export=tmp_path / "queue.json",
        )
        with TestClient(create_app(config), headers=OWNER) as client:
            client.headers["X-CSRF-Token"] = client.get(f"{API}/session").json()["csrf_token"]
            yield client


def test_get_requests_list(client: TestClient) -> None:
    """GET /api/v1/requests: available and three requests; no row has requirements or digest.

    The list has three requests and no row has the keys requirements or digest.
    """
    resp = client.get(f"{API}/requests")
    assert resp.status_code == 200
    data = resp.json()
    assert data["available"] is True
    assert len(data["requests"]) == 3
    for row in data["requests"]:
        assert "requirements" not in row
        assert "digest" not in row


def test_get_request_with_digest(client: TestClient) -> None:
    """GET /api/v1/requests/idea-mock-a has requirements and a 64-digit digest.

    An unknown id gives 404.
    """
    resp = client.get(f"{API}/requests/idea-mock-a")
    assert resp.status_code == 200
    data = resp.json()
    assert "requirements" in data
    assert "digest" in data
    assert len(data["digest"]) == 64
    # Verify the digest is correct
    expected_digest = hashlib.sha256(MOCK_REQUIREMENTS.encode()).hexdigest()
    assert data["digest"] == expected_digest

    resp = client.get(f"{API}/requests/unknown-id")
    assert resp.status_code == 404


def test_approve_idea_mock_a(client: TestClient) -> None:
    """POST .../idea-mock-a/approve with that digest gives 204 and an empty body.

    GET then shows "planning"; the same again gives 409.
    """
    resp = client.get(f"{API}/requests/idea-mock-a")
    digest = resp.json()["digest"]
    resp = client.post(f"{API}/requests/idea-mock-a/approve", json={"digest": digest})
    assert resp.status_code == 204
    assert resp.text == ""
    # GET then shows "planning"
    resp = client.get(f"{API}/requests/idea-mock-a")
    assert resp.json()["state"] == "planning"
    # The same again gives 409
    resp = client.post(f"{API}/requests/idea-mock-a/approve", json={"digest": digest})
    assert resp.status_code == 409


def test_approve_with_another_valid_digest(client: TestClient) -> None:
    """Approve with another valid digest gives 409."""
    # Create a different valid digest (64 hex chars)
    wrong_digest = "0" * 64
    resp = client.post(f"{API}/requests/idea-mock-a/approve", json={"digest": wrong_digest})
    assert resp.status_code == 409
    assert client.get(f"{API}/requests/idea-mock-a").json()["state"] == "wait_owner"


def test_approve_with_63_digits(client: TestClient) -> None:
    """With 63 digits gives 422, and the state stays wait_owner."""
    resp = client.get(f"{API}/requests/idea-mock-a")
    original_digest = resp.json()["digest"]
    # 63 digits - too short
    short_digest = original_digest[:63]
    resp = client.post(f"{API}/requests/idea-mock-a/approve", json={"digest": short_digest})
    assert resp.status_code == 422
    # State should still be wait_owner
    resp = client.get(f"{API}/requests/idea-mock-a")
    assert resp.json()["state"] == "wait_owner"


def test_approve_with_upper_case(client: TestClient) -> None:
    """Upper case gives 422, and the state stays wait_owner."""
    resp = client.get(f"{API}/requests/idea-mock-a")
    original_digest = resp.json()["digest"]
    # Upper case - doesn't match pattern [0-9a-f]{64}
    upper_digest = original_digest.upper()
    resp = client.post(f"{API}/requests/idea-mock-a/approve", json={"digest": upper_digest})
    assert resp.status_code == 422
    resp = client.get(f"{API}/requests/idea-mock-a")
    assert resp.json()["state"] == "wait_owner"


def test_approve_with_trailing_newline(client: TestClient) -> None:
    """A trailing newline gives 422, and the state stays wait_owner."""
    resp = client.get(f"{API}/requests/idea-mock-a")
    original_digest = resp.json()["digest"]
    # Trailing newline in the digest
    newline_digest = original_digest + "\n"
    resp = client.post(f"{API}/requests/idea-mock-a/approve", json={"digest": newline_digest})
    assert resp.status_code == 422
    resp = client.get(f"{API}/requests/idea-mock-a")
    assert resp.json()["state"] == "wait_owner"


def test_approve_with_no_body(client: TestClient) -> None:
    """No body gives 422, and the state stays wait_owner."""
    resp = client.post(f"{API}/requests/idea-mock-a/approve")
    assert resp.status_code == 422
    resp = client.get(f"{API}/requests/idea-mock-a")
    assert resp.json()["state"] == "wait_owner"


def test_approve_idea_mock_b(client: TestClient) -> None:
    """Approve of idea-mock-b gives 409."""
    resp = client.get(f"{API}/requests/idea-mock-b")
    digest = resp.json()["digest"]
    resp = client.post(f"{API}/requests/idea-mock-b/approve", json={"digest": digest})
    assert resp.status_code == 409


def test_approve_unknown_id(client: TestClient) -> None:
    """Approve of an unknown id 404."""
    resp = client.post(f"{API}/requests/unknown-id/approve", json={"digest": "a" * 64})
    assert resp.status_code == 404


def test_cancel_idea_mock_b(client: TestClient) -> None:
    """POST .../idea-mock-b/cancel gives 204 and then "cancelled"."""
    resp = client.post(f"{API}/requests/idea-mock-b/cancel")
    assert resp.status_code == 204
    resp = client.get(f"{API}/requests/idea-mock-b")
    assert resp.json()["state"] == "cancelled"


def test_cancel_idea_mock_c(client: TestClient) -> None:
    """Cancel of idea-mock-c gives 409."""
    resp = client.post(f"{API}/requests/idea-mock-c/cancel")
    assert resp.status_code == 409


def test_cancel_unknown_id(client: TestClient) -> None:
    """Cancel of an unknown id 404."""
    resp = client.post(f"{API}/requests/unknown-id/cancel")
    assert resp.status_code == 404


def test_live_shows_no_made_up_request(live: TestClient) -> None:
    """The installed page is open, and without the queue's report it holds nothing and does nothing."""
    assert live.get(f"{API}/requests").json() == {
        "available": False,
        "problem": "The queue has not reported any requests yet.",
        "requests": [],
    }
    digest = hashlib.sha256(b"made up").hexdigest()
    for method, path, body in (
        ("GET", "/requests/idea-mock-a", None),
        ("POST", "/requests/idea-mock-a/approve", {"digest": digest}),
        ("POST", "/requests/idea-mock-a/cancel", None),
    ):
        assert live.request(method, f"{API}{path}", json=body).status_code == 409, path
