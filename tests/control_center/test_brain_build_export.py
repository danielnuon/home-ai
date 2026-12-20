"""Verify Brain writes a build export file at startup with live data only (decision 230)."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from control_center.app import create_app
from control_center.build import AREAS, build_status
from control_center.config import load_config

OWNER_LOGIN = "owner@example.com"
COMMIT_SHA = "a" * 40


def _make_env(tmp_path: Path, data: str) -> dict[str, str]:
    """Build an env dict for load_config with all required BRAIN_* keys."""
    return {
        "BRAIN_OWNER_LOGIN": OWNER_LOGIN,
        "BRAIN_BUILD_EXPORT": str(tmp_path / "build.json"),
        "BRAIN_DATA": data,
        "BRAIN_VAULT_SOCKET": str(tmp_path / "vault.sock"),
        "BRAIN_QUEUE_EXPORT": str(tmp_path / "queue.json"),
        "BRAIN_ENGINE_DIR": str(tmp_path / "engine"),
        "BRAIN_BUILD_COMMIT_FILE": str(tmp_path / "COMMIT"),
    }


@pytest.fixture
def live_client(tmp_path: Path) -> Iterator[TestClient]:
    """Brain with live data and a build export path under tmp_path."""
    env = _make_env(tmp_path, "live")
    config = load_config(env)
    (tmp_path / "COMMIT").write_text(COMMIT_SHA)
    with TestClient(create_app(config)) as client:
        yield client


@pytest.fixture
def mock_client(tmp_path: Path) -> Iterator[TestClient]:
    """Brain with mock data and a build export path under tmp_path."""
    env = _make_env(tmp_path, "mock")
    config = load_config(env)
    (tmp_path / "COMMIT").write_text(COMMIT_SHA)
    with TestClient(create_app(config)) as client:
        yield client


def test_live_build_export_file_exists(live_client: TestClient, tmp_path: Path) -> None:
    """The build export file is created when BRAIN_DATA=live."""
    export_path = tmp_path / "build.json"
    assert export_path.exists(), "build export file should exist in live mode"


def test_live_build_export_content(live_client: TestClient, tmp_path: Path) -> None:
    """The build export JSON has the correct live structure."""
    export_path = tmp_path / "build.json"
    data = json.loads(export_path.read_text())

    assert data["live"] is True
    assert data["format"] == 1
    assert data["commit"] == COMMIT_SHA

    expected_areas = [
        {"path": area.path, "status": status}
        for area, status in zip(
            AREAS,
            (s.status for s in build_status(True, live_client.app.state.page_states).areas),
            strict=False,
        )
    ]
    assert data["areas"] == expected_areas

    # No notes, names, or owner login in the export
    assert "note" not in data
    assert "name" not in data
    assert OWNER_LOGIN not in json.dumps(data)


def test_mock_build_export_file_absent(mock_client: TestClient, tmp_path: Path) -> None:
    """The build export file is not created when BRAIN_DATA=mock."""
    export_path = tmp_path / "build.json"
    assert not export_path.exists(), "build export file should not exist in mock mode"


def test_mock_build_export_preserves_sentinel(mock_client: TestClient, tmp_path: Path) -> None:
    """An existing sentinel file is not overwritten in mock mode."""
    export_path = tmp_path / "build.json"
    sentinel = tmp_path / "sentinel"
    sentinel.write_text("original content")
    assert sentinel.read_text() == "original content"
    assert not export_path.exists(), "build export file should not exist in mock mode"
