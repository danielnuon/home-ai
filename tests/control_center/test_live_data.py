"""The installed Brain shows no fixture data and flags what is not built (decision 222)."""

import dataclasses
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from control_center.app import create_app
from control_center.build import AREAS
from control_center.config import ConfigError, load_config
from tests.control_center.conftest import make_config

API = "/api/v1"
OWNER = {"Tailscale-User-Login": "owner@example.com"}


@pytest.fixture
def live() -> Iterator[TestClient]:
    """Brain with live data, signed in as the Owner with a session open."""
    config = dataclasses.replace(
        make_config(dev_identity=False, owner_login="owner@example.com"), data="live"
    )
    with TestClient(create_app(config), headers=OWNER) as client:
        client.headers["X-CSRF-Token"] = client.get(f"{API}/session").json()["csrf_token"]
        yield client


def _get_paths(client: TestClient) -> list[str]:
    """Every GET path in the API without a path parameter."""
    schema = client.app.openapi()  # type: ignore[attr-defined]
    return [
        path.removeprefix(API)
        for path, ops in schema["paths"].items()
        if "get" in ops and "{" not in path and path != f"{API}/events"
    ]


def test_every_unbuilt_api_answers_not_built_and_the_rest_answer(live: TestClient) -> None:
    """No GET serves fixture data: an unbuilt area answers 404, a built one answers 200."""
    blocked = {prefix for area in AREAS if area.status == "not_built" for prefix in area.api}
    for path in _get_paths(live):
        answer = live.get(f"{API}{path}")
        if any(path == p or path.startswith(p + "/") for p in blocked):
            assert answer.status_code == 404, path
            assert answer.json()["error"] == "not_built", path
        else:
            assert answer.status_code == 200, (path, answer.text)


def test_built_pages_start_empty(live: TestClient) -> None:
    """Approvals, Security and the badges hold nothing a fixture made."""
    assert live.get(f"{API}/approvals").json() == []
    security = live.get(f"{API}/security").json()
    for key in ("tiles", "flags", "denied", "allowlist", "devices", "passkeys", "audit"):
        assert security[key] == [], key
    assert live.get(f"{API}/platform").json()["badges"] == {}


def test_build_status_flags_unbuilt_pages(live: TestClient, client: TestClient) -> None:
    """Live data reports each page's status; the mock world counts every page as built."""
    status = live.get(f"{API}/build").json()
    assert status["live"] is True
    by_path = {a["path"]: a for a in status["areas"]}
    assert by_path["/settings"]["status"] == "built"
    assert by_path["/finance"]["status"] == "not_built"
    assert by_path["/finance"]["phase"] == "Phase 10"
    mock = client.get(f"{API}/build").json()
    assert mock["live"] is False
    assert {a["status"] for a in mock["areas"]} == {"built"}


def test_live_data_is_refused_with_the_dev_identity() -> None:
    """The dev identity is for the mock world only."""
    with pytest.raises(ConfigError):
        load_config({"BRAIN_DEV_IDENTITY": "1", "BRAIN_DATA": "live"})
    with pytest.raises(ConfigError):
        load_config({"BRAIN_DATA": "real", "BRAIN_OWNER_LOGIN": "o@example.com"})
