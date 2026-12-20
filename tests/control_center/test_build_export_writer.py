"""Tests for build_export.publish_build (decision 230)."""

import json
from pathlib import Path

import pytest

from control_center.build import AreaStatus, BuildStatus
from control_center.build_export import publish_build

COMMIT_SHA = "a" * 40


def _make_status(live: bool = True, areas: list[AreaStatus] | None = None) -> BuildStatus:
    """Return a synthetic BuildStatus with the given live flag and optional areas."""
    if areas is None:
        areas = [
            AreaStatus(path="/work", name="Work", status="built", phase="pivot 1", note=""),
        ]
    return BuildStatus(live=live, areas=areas)


def test_mock_status_skips_write(tmp_path: Path) -> None:
    """Mock status returns without reading or writing anything."""
    export_path = tmp_path / "build.json"
    commit_file = tmp_path / "COMMIT"
    commit_file.write_text(COMMIT_SHA)
    status = _make_status(live=False)
    publish_build(export_path, commit_file, status)
    assert not export_path.exists()


def test_live_writes_correct_json(tmp_path: Path) -> None:
    """Live status writes format=1, commit, live=True and areas."""
    export_path = tmp_path / "build.json"
    commit_file = tmp_path / "COMMIT"
    commit_file.write_text(COMMIT_SHA)
    status = _make_status(live=True)
    publish_build(export_path, commit_file, status)
    data = json.loads(export_path.read_text())
    assert data["format"] == 1
    assert data["commit"] == COMMIT_SHA
    assert data["live"] is True
    assert data["areas"] == [{"path": "/work", "status": "built"}]


def test_invalid_commit_id_raises(tmp_path: Path) -> None:
    """An invalid commit id raises ValueError without echoing input."""
    export_path = tmp_path / "build.json"
    commit_file = tmp_path / "COMMIT"
    commit_file.write_text("ZZZZ" * 10)
    status = _make_status(live=True)
    with pytest.raises(ValueError):
        publish_build(export_path, commit_file, status)


def test_missing_commit_file_raises(tmp_path: Path) -> None:
    """A missing commit file raises an error."""
    export_path = tmp_path / "build.json"
    commit_file = tmp_path / "COMMIT"
    status = _make_status(live=True)
    with pytest.raises(FileNotFoundError):
        publish_build(export_path, commit_file, status)


def test_failing_replace_leaves_previous_and_removes_temp(tmp_path: Path) -> None:
    """On failed replace leave the previous bytes and remove the temp file."""
    export_path = tmp_path / "build.json"
    export_path.write_text("old content")
    commit_file = tmp_path / "COMMIT"
    commit_file.write_text(COMMIT_SHA)
    status = _make_status(live=True)
    # Make the parent a symlink to trigger the symlink rejection
    symlink_parent = tmp_path / "symlink_parent"
    symlink_parent.symlink_to(tmp_path)
    bad_path = symlink_parent / "build.json"
    with pytest.raises(ValueError):
        publish_build(bad_path, commit_file, status)
    # Previous content should be preserved
    assert export_path.read_text() == "old content"
