"""Tests for mock vault destinations in the areas response."""

from fastapi.testclient import TestClient


def test_areas_has_destinations(client: TestClient) -> None:
    """GET /api/v1/areas returns destinations for internal areas, sorted by name."""
    resp = client.get("/api/v1/areas")
    assert resp.status_code == 200
    data = resp.json()
    destinations = data["destinations"]
    assert len(destinations) > 0
    # Every destination must be internal
    for dest in destinations:
        assert dest["cls"] == "internal"
    # Sorted by name
    names = [d["name"] for d in destinations]
    assert names == sorted(names)
    # Slugs must be the mock's internal areas
    slugs = {d["slug"] for d in destinations}
    assert slugs == {"home-yard", "vehicles"}


def test_post_capture_for_each_destination(client: TestClient) -> None:
    """POST /api/v1/capture answers 200 for every destination."""
    resp = client.get("/api/v1/areas")
    assert resp.status_code == 200
    data = resp.json()
    destinations = data["destinations"]
    for dest in destinations:
        slug = dest["slug"]
        capture_resp = client.post("/api/v1/capture", json={"area": slug, "text": "Test note"})
        assert capture_resp.status_code == 200, f"Failed for area {slug}"
