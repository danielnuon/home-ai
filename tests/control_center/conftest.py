"""Shared fixtures: an app on mock backends, and a client that has opened a session."""

import os
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aiplatform.aivault.service import VaultService
from aiplatform.ipc import JsonLineServer
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import SUBDIRS, class_dir
from control_center.app import create_app
from control_center.config import Config


def make_config(*, dev_identity: bool = True, owner_login: str | None = None) -> Config:
    """A loopback config with no built front end."""
    return Config(
        backends="mock",
        dev_identity=dev_identity,
        owner_login=owner_login,
        host="127.0.0.1",
        port=8406,
        web_dist=Path("/nonexistent"),
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    """A client with a session open and its CSRF token set on every request."""
    with TestClient(create_app(make_config())) as test_client:
        token = test_client.get("/api/v1/session").json()["csrf_token"]
        test_client.headers["X-CSRF-Token"] = token
        yield test_client


def step_up(client: TestClient) -> str:
    """Run the mock passkey round and return a fresh proof."""
    challenge = client.post("/api/v1/step-up/challenge").json()["challenge"]
    answer = client.post(
        "/api/v1/step-up/verify", json={"challenge": challenge, "assertion": f"virtual:{challenge}"}
    )
    proof: str = answer.json()["proof"]
    return proof


@contextmanager
def empty_vault_service(root: Path) -> Iterator[Path]:
    """A real ``aivault`` service over an empty vault at ``root``; yields its socket.

    It answers this test's own user as Brain. Live Brain has no mock vault, so its sweeps need one.
    """
    for cls in DataClass:
        for sub in SUBDIRS[cls]:
            (class_dir(root, cls) / sub).mkdir(parents=True, exist_ok=True)
    (root / "_system").mkdir(exist_ok=True)
    service = VaultService(root, brain_uid=os.getuid(), tools_uid=-1)
    service.refresh()
    socket_path = Path(tempfile.mkdtemp(prefix="av")) / "v.sock"  # short: AF_UNIX path limit
    server = JsonLineServer(socket_path, service.handle, mode=0o600)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield socket_path
    finally:
        server.shutdown()
        server.server_close()
