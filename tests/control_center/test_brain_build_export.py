"""Build export at startup: writes the file, or logs and continues on failure."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from control_center.app import create_app
from control_center.build import build_status
from control_center.config import load_config


def _make_env(
    tmp_path: Path,
    data: str = "mock",
    build_export: str | None = None,
    build_commit_file: str | None = None,
) -> dict[str, str]:
    """Build a BRAIN_* env dict for load_config."""
    env: dict[str, str] = {
        "BRAIN_OWNER_LOGIN": "owner@example.com",
        "BRAIN_DATA": data,
        "BRAIN_BUILD_EXPORT": str(tmp_path / build_export) if build_export else "",
        "BRAIN_BUILD_COMMIT_FILE": str(tmp_path / build_commit_file)
        if build_commit_file
        else str(tmp_path / "COMMIT"),
        "BRAIN_VAULT_SOCKET": str(tmp_path / "vault.sock"),
        "BRAIN_QUEUE_EXPORT": str(tmp_path / "queue.json"),
        "BRAIN_ENGINE_DIR": str(tmp_path / "engine"),
    }
    # Remove empty values so load_config skips them
    return {k: v for k, v in env.items() if v}


def test_live_with_valid_commit_file(tmp_path: Path) -> None:
    """The JSON has exactly format, commit, live, areas with correct values."""
    commit_file = tmp_path / "COMMIT"
    commit_file.write_bytes(b"a" * 40 + b"\n")
    build_export_path = tmp_path / "export.json"

    env = {
        "BRAIN_OWNER_LOGIN": "owner@example.com",
        "BRAIN_DATA": "live",
        "BRAIN_BUILD_EXPORT": str(build_export_path),
        "BRAIN_BUILD_COMMIT_FILE": str(commit_file),
        "BRAIN_VAULT_SOCKET": str(tmp_path / "vault.sock"),
        "BRAIN_QUEUE_EXPORT": str(tmp_path / "queue.json"),
        "BRAIN_ENGINE_DIR": str(tmp_path / "engine"),
    }
    config = load_config(env)
    with TestClient(create_app(config)) as client:
        assert build_export_path.exists()
        data = json.loads(build_export_path.read_text())
        assert set(data.keys()) == {"format", "commit", "live", "areas"}
        assert data["format"] == 1
        assert data["commit"] == "a" * 40
        assert data["live"] is True
        areas = data["areas"]
        expected_areas = [
            {"path": a.path, "status": a.status}
            for a in build_status(True, client.app.state.page_states).areas
        ]  # type: ignore[attr-defined]
        assert areas == expected_areas
        assert "Tailscale-User-Login" not in data


def test_live_no_commit_file_with_old_export(tmp_path: Path, caplog) -> None:
    """Brain starts, health answers 200, old export is gone, a warning is logged."""
    commit_file = tmp_path / "COMMIT"
    build_export_path = tmp_path / "export.json"
    build_export_path.write_text("old content")

    env = {
        "BRAIN_OWNER_LOGIN": "owner@example.com",
        "BRAIN_DATA": "live",
        "BRAIN_BUILD_EXPORT": str(build_export_path),
        "BRAIN_BUILD_COMMIT_FILE": str(commit_file),
        "BRAIN_VAULT_SOCKET": str(tmp_path / "vault.sock"),
        "BRAIN_QUEUE_EXPORT": str(tmp_path / "queue.json"),
        "BRAIN_ENGINE_DIR": str(tmp_path / "engine"),
    }
    config = load_config(env)
    with TestClient(create_app(config)) as client:
        assert client.get("/health").status_code == 200
        assert not build_export_path.exists()
        assert len(caplog.records) == 1
        assert caplog.records[0].levelname == "WARNING"
        assert "path" not in caplog.text.lower()


def test_live_invalid_commit_file(tmp_path: Path, caplog) -> None:
    """Invalid commit: Brain starts, health answers 200, old export is gone."""
    commit_file = tmp_path / "COMMIT"
    commit_file.write_text("not-a-commit")
    build_export_path = tmp_path / "export.json"
    build_export_path.write_text("old content")

    env = {
        "BRAIN_OWNER_LOGIN": "owner@example.com",
        "BRAIN_DATA": "live",
        "BRAIN_BUILD_EXPORT": str(build_export_path),
        "BRAIN_BUILD_COMMIT_FILE": str(commit_file),
        "BRAIN_VAULT_SOCKET": str(tmp_path / "vault.sock"),
        "BRAIN_QUEUE_EXPORT": str(tmp_path / "queue.json"),
        "BRAIN_ENGINE_DIR": str(tmp_path / "engine"),
    }
    config = load_config(env)
    with TestClient(create_app(config)) as client:
        assert client.get("/health").status_code == 200
        assert not build_export_path.exists()
        assert len(caplog.records) == 1
        assert caplog.records[0].levelname == "WARNING"
        assert "path" not in caplog.text.lower()


def test_live_export_folder_missing(tmp_path: Path) -> None:
    """Export folder does not exist: Brain starts and /health answers 200."""
    build_export_path = tmp_path / "nonexistent" / "export.json"

    commit_file = tmp_path / "COMMIT"
    commit_file.write_bytes(b"a" * 40 + b"\n")

    env = {
        "BRAIN_OWNER_LOGIN": "owner@example.com",
        "BRAIN_DATA": "live",
        "BRAIN_BUILD_EXPORT": str(build_export_path),
        "BRAIN_BUILD_COMMIT_FILE": str(commit_file),
        "BRAIN_VAULT_SOCKET": str(tmp_path / "vault.sock"),
        "BRAIN_QUEUE_EXPORT": str(tmp_path / "queue.json"),
        "BRAIN_ENGINE_DIR": str(tmp_path / "engine"),
    }
    config = load_config(env)
    with TestClient(create_app(config)) as client:
        assert client.get("/health").status_code == 200


def test_live_without_build_export(tmp_path: Path) -> None:
    """No BRAIN_BUILD_EXPORT: nothing is written in tmp_path by the export."""
    commit_file = tmp_path / "COMMIT"
    commit_file.write_bytes(b"a" * 40 + b"\n")

    env = {
        "BRAIN_OWNER_LOGIN": "owner@example.com",
        "BRAIN_DATA": "live",
        "BRAIN_BUILD_COMMIT_FILE": str(commit_file),
        "BRAIN_VAULT_SOCKET": str(tmp_path / "vault.sock"),
        "BRAIN_QUEUE_EXPORT": str(tmp_path / "queue.json"),
        "BRAIN_ENGINE_DIR": str(tmp_path / "engine"),
    }
    config = load_config(env)
    with TestClient(create_app(config)):
        files = list(tmp_path.rglob("*.json"))
        assert files == []


def test_mock_with_old_export_unchanged(tmp_path: Path) -> None:
    """Mock with an old export file there: its bytes are unchanged."""
    build_export_path = tmp_path / "export.json"
    original_content = b"old mock content"
    build_export_path.write_bytes(original_content)

    env = {
        "BRAIN_OWNER_LOGIN": "owner@example.com",
        "BRAIN_DATA": "mock",
        "BRAIN_BUILD_EXPORT": str(build_export_path),
        "BRAIN_BUILD_COMMIT_FILE": str(tmp_path / "COMMIT"),
        "BRAIN_VAULT_SOCKET": str(tmp_path / "vault.sock"),
        "BRAIN_QUEUE_EXPORT": str(tmp_path / "queue.json"),
        "BRAIN_ENGINE_DIR": str(tmp_path / "engine"),
    }
    config = load_config(env)
    with TestClient(create_app(config)):
        assert build_export_path.read_bytes() == original_content
