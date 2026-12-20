"""Verify build_export and build_commit_file settings in Config."""

from pathlib import Path

from control_center.config import load_config

OWNER_LOGIN = "owner@example.com"


def _make_base_env() -> dict[str, str]:
    """Build a minimal env dict with all required BRAIN_* keys."""
    return {
        "BRAIN_OWNER_LOGIN": OWNER_LOGIN,
        "BRAIN_DATA": "mock",
        "BRAIN_VAULT_SOCKET": "/tmp/vault.sock",
        "BRAIN_QUEUE_EXPORT": "/tmp/queue.json",
        "BRAIN_ENGINE_DIR": "/tmp/engine",
    }


def test_build_export_omitted_is_none(tmp_path: Path) -> None:
    """When BRAIN_BUILD_EXPORT is absent, build_export is None."""
    env = _make_base_env()
    config = load_config(env)
    assert config.build_export is None


def test_build_export_empty_string_is_none(tmp_path: Path) -> None:
    """When BRAIN_BUILD_EXPORT is empty, build_export is None."""
    env = _make_base_env()
    env["BRAIN_BUILD_EXPORT"] = ""
    config = load_config(env)
    assert config.build_export is None


def test_build_export_explicit_path(tmp_path: Path) -> None:
    """When BRAIN_BUILD_EXPORT is set, build_export points to that path."""
    export_path = tmp_path / "build.json"
    env = _make_base_env()
    env["BRAIN_BUILD_EXPORT"] = str(export_path)
    config = load_config(env)
    assert config.build_export == export_path


def test_build_commit_file_default() -> None:
    """When BRAIN_BUILD_COMMIT_FILE is absent, build_commit_file uses the release default."""
    env = _make_base_env()
    config = load_config(env)
    assert config.build_commit_file == Path("/opt/aiplatform/current/COMMIT")


def test_build_commit_file_explicit(tmp_path: Path) -> None:
    """When BRAIN_BUILD_COMMIT_FILE is set, build_commit_file uses that path."""
    commit_path = tmp_path / "COMMIT"
    env = _make_base_env()
    env["BRAIN_BUILD_COMMIT_FILE"] = str(commit_path)
    config = load_config(env)
    assert config.build_commit_file == commit_path
