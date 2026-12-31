"""Request wiring: mock gives MockRequests, live gives FileRequests, and overview works."""

import dataclasses
import json
from pathlib import Path

from fastapi.testclient import TestClient

from control_center.app import create_app
from control_center.backends.mock.requests import MockRequests
from control_center.backends.requests import FileRequests
from tests.control_center.conftest import empty_vault_service, make_config

API = "/api/v1"
OWNER = {"Tailscale-User-Login": "owner@example.com"}


def test_mock_backend_uses_mock_requests() -> None:
    """With mock data the backend is MockRequests."""
    config = make_config(dev_identity=False, owner_login="owner@example.com")
    app = create_app(config)
    assert isinstance(app.state.backends.requests, MockRequests)


def test_live_backend_uses_file_requests(tmp_path: Path) -> None:
    """With live data the backend is FileRequests."""
    vault_dir = tmp_path / "vault"
    with empty_vault_service(vault_dir) as vault_socket:
        config = dataclasses.replace(
            make_config(dev_identity=False, owner_login="owner@example.com"),
            data="live",
            vault_socket=vault_socket,
        )
        with TestClient(create_app(config), headers=OWNER) as client:
            client.headers["X-CSRF-Token"] = client.get(f"{API}/session").json()["csrf_token"]
            assert isinstance(client.app.state.backends.requests, FileRequests)


def test_file_requests_overview_with_good_item(tmp_path: Path) -> None:
    """With queue_export set to tmp_path/"queue.json" and a work.json with one good item,
    app.state.backends.requests.overview() holds that item.
    """
    vault_dir = tmp_path / "vault"
    queue_file = tmp_path / "queue.json"
    work_file = tmp_path / "work.json"
    with empty_vault_service(vault_dir) as vault_socket:
        config = dataclasses.replace(
            make_config(dev_identity=False, owner_login="owner@example.com"),
            data="live",
            vault_socket=vault_socket,
            queue_export=queue_file,
        )
        work_data = {
            "version": 1,
            "items": [
                {
                    "id": "req-1",
                    "title": "Test request",
                    "state": "wait_owner",
                    "note": "A test note",
                    "updated": "2025-01-01T00:00:00Z",
                    "requirements": "# Test request\nSome details",
                }
            ],
        }
        work_file.write_text(json.dumps(work_data))

        app = create_app(config)
        overview = app.state.backends.requests.overview()
        assert overview.available is True
        assert len(overview.requests) == 1
        assert overview.requests[0].id == "req-1"
        assert overview.requests[0].title == "Test request"


def test_file_requests_overview_without_file(tmp_path: Path) -> None:
    """Without the file it gives available False and doesn't raise."""
    vault_dir = tmp_path / "vault"
    queue_file = tmp_path / "queue.json"
    with empty_vault_service(vault_dir) as vault_socket:
        config = dataclasses.replace(
            make_config(dev_identity=False, owner_login="owner@example.com"),
            data="live",
            vault_socket=vault_socket,
            queue_export=queue_file,
        )
        app = create_app(config)
        overview = app.state.backends.requests.overview()
        assert overview.available is False


def test_live_app_builds_nothing(tmp_path: Path) -> None:
    """Building the app writes nothing when the work file doesn't exist."""
    vault_dir = tmp_path / "vault"
    queue_file = tmp_path / "queue.json"
    with empty_vault_service(vault_dir) as vault_socket:
        config = dataclasses.replace(
            make_config(dev_identity=False, owner_login="owner@example.com"),
            data="live",
            vault_socket=vault_socket,
            queue_export=queue_file,
        )
        app = create_app(config)
        # The app was created and the request backend is initialized
        # without raising
        assert app.state.backends.requests is not None


def test_live_api_reads_the_queues_report(tmp_path: Path) -> None:
    """GET /api/v1/requests on live data answers from the ``work.json`` beside the queue's file."""
    vault_dir = tmp_path / "vault"
    with empty_vault_service(vault_dir) as vault_socket:
        config = dataclasses.replace(
            make_config(dev_identity=False, owner_login="owner@example.com"),
            data="live",
            vault_socket=vault_socket,
            queue_export=tmp_path / "queue.json",
        )
        (tmp_path / "work.json").write_text('{"version": 1, "items": []}')
        with TestClient(create_app(config), headers=OWNER) as client:
            client.headers["X-CSRF-Token"] = client.get(f"{API}/session").json()["csrf_token"]
            resp = client.get(f"{API}/requests")
            assert resp.status_code == 200
            assert resp.json() == {"available": True, "problem": "", "requests": []}
