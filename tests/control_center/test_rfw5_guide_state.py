"""Guide state on the installed composition and the mock app."""

from dataclasses import replace
from pathlib import Path
from typing import cast

from fastapi.testclient import TestClient

from aiplatform.inference.router import Router
from control_center import build
from control_center.app import create_app
from control_center.backends.live_ideas import live_ideas
from control_center.backends.protocols import Backends
from control_center.backends.vault_client import AivaultVault
from control_center.wiring import build_mock_backends
from tests.control_center.conftest import make_config

NOWHERE = Path("/nonexistent")


def _installed() -> Backends:
    """The installed backends: real gate, ops daemon and engine."""
    backends, _ = build_mock_backends(
        NOWHERE / "gate.sock", "standin", live=True, ops_socket=NOWHERE / "ops.sock"
    )
    chat = live_ideas(cast(Router, None), AivaultVault(NOWHERE), NOWHERE, lambda _id, _text: "")
    return replace(backends, ideas=chat)


def test_search_note_no_longer_says_guide_arrives_with_stage_w1() -> None:
    """The installed composition's /search note no longer mentions stage W1."""
    backends = _installed()
    states = build.derive(backends)
    _, note = states.statuses["/search"]
    assert "stage W1" not in note


def test_post_guide_ask_returns_200_on_mock_app() -> None:
    """POST /api/v1/guide/ask on the mock app still answers 200."""
    app = create_app(make_config())
    with TestClient(app) as client:
        client.headers["X-CSRF-Token"] = client.get("/api/v1/session").json()["csrf_token"]
        resp = client.post("/api/v1/guide/ask", json={"question": "test", "page": "/search"})
        assert resp.status_code == 200
