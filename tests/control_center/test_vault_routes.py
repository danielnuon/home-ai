"""Tests for the vault routes: areas, notes, vault-today and capture."""

import dataclasses
from pathlib import Path

from fastapi.testclient import TestClient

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


OWNER = {"Tailscale-User-Login": "owner@example.com"}


def test_get_areas(client: TestClient) -> None:
    """GET /api/v1/areas returns 3 areas sorted by name with correct counts."""
    resp = client.get("/api/v1/areas")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["areas"]) == 3
    names = [a["name"] for a in data["areas"]]
    assert names == ["Home and yard", "Side projects", "Vehicles"]
    home = data["areas"][0]
    assert home["slug"] == "home-yard"
    assert home["open_projects"] == 2
    assert home["overdue"] == 1
    assert home["waiting"] == 1


def test_get_area_home_yard(client: TestClient) -> None:
    """GET /api/v1/areas/home-yard has overdue roof-repair and waiting gutters."""
    resp = client.get("/api/v1/areas/home-yard")
    assert resp.status_code == 200
    data = resp.json()
    assert data["slug"] == "home-yard"
    assert len(data["overdue"]) == 1
    assert data["overdue"][0]["rel"] == "projects/roof-repair.md"
    assert len(data["waiting"]) == 1
    assert data["waiting"][0]["rel"] == "projects/gutters.md"
    assert data["waiting"][0]["detail"] == "Waiting on the city about the downspout"


def test_get_area_not_found(client: TestClient) -> None:
    """GET /api/v1/areas/nowhere answers 404."""
    resp = client.get("/api/v1/areas/nowhere")
    assert resp.status_code == 404


def test_get_note_internal(client: TestClient) -> None:
    """GET /api/v1/notes/internal/projects/roof-repair.md returns the note."""
    resp = client.get("/api/v1/notes/internal/projects/roof-repair.md")
    assert resp.status_code == 200
    data = resp.json()
    assert data["title"] == "Roof repair"
    assert data["front"]["status"] == "active"
    assert data["body"].startswith("# Roof repair")


def test_get_note_missing(client: TestClient) -> None:
    """GET /api/v1/notes/internal/missing.md answers 404."""
    resp = client.get("/api/v1/notes/internal/missing.md")
    assert resp.status_code == 404


def test_get_note_restricted(client: TestClient) -> None:
    """GET /api/v1/notes/restricted/x.md answers 403 or 401."""
    resp = client.get("/api/v1/notes/restricted/x.md")
    assert resp.status_code >= 400
    assert resp.status_code not in (200, 404)


def test_vault_today(client: TestClient) -> None:
    """GET /api/v1/vault-today has overdue roof repair and due_soon garden planner."""
    resp = client.get("/api/v1/vault-today")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["overdue"]) >= 1
    assert data["overdue"][0]["rel"] == "projects/roof-repair.md"
    assert len(data["due_soon"]) >= 1
    assert data["due_soon"][0]["rel"] == "projects/garden-planner.md"


def test_post_capture(client: TestClient) -> None:
    """POST /api/v1/capture creates a note and it can be read back."""
    resp = client.post("/api/v1/capture", json={"area": "vehicles", "text": "Oil change soon"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["rel"].startswith("captures/")
    assert data["cls"] == "internal"
    read_resp = client.get(f"/api/v1/notes/internal/{data['rel']}")
    assert read_resp.status_code == 200


def test_post_capture_validation(client: TestClient) -> None:
    """POST /api/v1/capture with bad input answers 422."""
    # restricted class
    resp = client.post(
        "/api/v1/capture", json={"area": "vehicles", "text": "Oil", "cls": "restricted"}
    )
    assert resp.status_code == 422
    # empty text
    resp = client.post("/api/v1/capture", json={"area": "vehicles", "text": ""})
    assert resp.status_code == 422
    # bad area
    resp = client.post("/api/v1/capture", json={"area": "Bad Area", "text": "Oil"})
    assert resp.status_code == 422
    # too long text
    resp = client.post("/api/v1/capture", json={"area": "vehicles", "text": "x" * 10001})
    assert resp.status_code == 422


def test_post_capture_unknown_area(client: TestClient) -> None:
    """POST /api/v1/capture with unknown area answers 4xx, not 200."""
    resp = client.post("/api/v1/capture", json={"area": "nowhere", "text": "Oil"})
    assert resp.status_code != 200
    assert resp.status_code >= 400


def _live(tmp_path: Path) -> TestClient:
    config = dataclasses.replace(
        make_config(dev_identity=False, owner_login="owner@example.com"),
        data="live",
        vault_socket=tmp_path / "absent.sock",
    )
    return TestClient(create_app(config), headers=OWNER)


def test_live_brain_reads_the_vault_through_aivault_only(tmp_path: Path) -> None:
    """Live Brain has no mock vault: with the service down, its reads say so (409)."""
    with _live(tmp_path) as client:
        for resp in (client.get("/api/v1/areas"), client.get("/api/v1/vault-today")):
            assert resp.status_code == 409
            assert "vault service" in resp.json()["reason"]


def test_live_brain_build_lists_areas_and_capture_built(tmp_path: Path) -> None:
    """Live Brain: /api/v1/build lists /areas and /capture as built (aivault client wired)."""
    with _live(tmp_path) as client:
        resp = client.get("/api/v1/build")
        assert resp.status_code == 200
        status = {entry["path"]: entry["status"] for entry in resp.json()["areas"]}
        assert status["/areas"] == "built"
        assert status["/capture"] == "built"
