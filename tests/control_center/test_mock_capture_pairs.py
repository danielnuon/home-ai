"""Tests for mock capture pairs: valid and mismatched class/area combinations."""

from pathlib import Path

from fastapi.testclient import TestClient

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


def test_destinations_triples(client: TestClient) -> None:
    """GET /api/v1/areas destinations triples match Home and yard, Side projects, Vehicles."""
    resp = client.get("/api/v1/areas")
    assert resp.status_code == 200
    data = resp.json()
    dests = data["destinations"]
    # Exactly three destinations, no duplicates
    assert len(dests) == 3
    slugs = [d["slug"] for d in dests]
    assert len(slugs) == len(set(slugs)), "No duplicate slugs"
    # Name order: Home and yard, Side projects, Vehicles
    assert dests[0] == {"slug": "home-yard", "name": "Home and yard", "cls": "internal"}
    assert dests[1] == {"slug": "side-projects", "name": "Side projects", "cls": "public"}
    assert dests[2] == {"slug": "vehicles", "name": "Vehicles", "cls": "internal"}
    # No restricted entries
    for d in dests:
        assert d["cls"] != "restricted"


def test_capture_vehicles_internal_accepted(client: TestClient) -> None:
    """POST /api/v1/capture with vehicles area and internal class is accepted."""
    resp = client.post(
        "/api/v1/capture",
        json={"area": "vehicles", "cls": "internal", "text": "Oil change soon"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["cls"] == "internal"
    assert data["rel"].startswith("captures/")


def test_capture_side_projects_public_accepted(client: TestClient) -> None:
    """POST /api/v1/capture with side-projects area and public class is accepted."""
    resp = client.post(
        "/api/v1/capture",
        json={"area": "side-projects", "cls": "public", "text": "New idea"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["cls"] == "public"
    assert data["rel"].startswith("captures/")


def test_capture_vehicles_public_refused(client: TestClient) -> None:
    """POST /api/v1/capture with vehicles area and public class is refused (4xx)."""
    resp = client.post(
        "/api/v1/capture",
        json={"area": "vehicles", "cls": "public", "text": "Oil change soon"},
    )
    assert resp.status_code >= 400
    assert resp.status_code < 500


def test_capture_side_projects_internal_refused(client: TestClient) -> None:
    """POST /api/v1/capture with side-projects area and internal class is refused (4xx)."""
    resp = client.post(
        "/api/v1/capture",
        json={"area": "side-projects", "cls": "internal", "text": "New idea"},
    )
    assert resp.status_code >= 400
    assert resp.status_code < 500
