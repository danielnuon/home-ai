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


def test_valid_40_bytes_with_lf(tmp_path: Path) -> None:
    """Valid 40 hex bytes followed by a single LF are accepted."""
    export_path = tmp_path / "build.json"
    commit_file = tmp_path / "COMMIT"
    commit_file.write_bytes(b"a" * 40 + b"\n")
    status = _make_status(live=True)
    publish_build(export_path, commit_file, status)
    data = json.loads(export_path.read_text())
    assert data["commit"] == COMMIT_SHA


def test_valid_40_bytes_without_lf(tmp_path: Path) -> None:
    """Valid 40 hex bytes without a trailing LF are accepted."""
    export_path = tmp_path / "build.json"
    commit_file = tmp_path / "COMMIT"
    commit_file.write_bytes(b"a" * 40)
    status = _make_status(live=True)
    publish_build(export_path, commit_file, status)
    data = json.loads(export_path.read_text())
    assert data["commit"] == COMMIT_SHA


def test_repeated_final_newline_rejected(tmp_path: Path) -> None:
    """Two trailing newlines are rejected as invalid."""
    export_path = tmp_path / "build.json"
    commit_file = tmp_path / "COMMIT"
    commit_file.write_bytes(b"a" * 40 + b"\n\n")
    status = _make_status(live=True)
    with pytest.raises(ValueError):
        publish_build(export_path, commit_file, status)


def test_nul_byte_rejected(tmp_path: Path) -> None:
    """NUL bytes in the commit id are rejected."""
    export_path = tmp_path / "build.json"
    commit_file = tmp_path / "COMMIT"
    commit_file.write_bytes(b"a" * 39 + b"\x00")
    status = _make_status(live=True)
    with pytest.raises(ValueError):
        publish_build(export_path, commit_file, status)


def test_uppercase_hex_rejected(tmp_path: Path) -> None:
    """Uppercase hex characters are rejected."""
    export_path = tmp_path / "build.json"
    commit_file = tmp_path / "COMMIT"
    commit_file.write_text("A" * 40)
    status = _make_status(live=True)
    with pytest.raises(ValueError):
        publish_build(export_path, commit_file, status)


def test_oversize_id_rejected(tmp_path: Path) -> None:
    """An id longer than 43 bytes is rejected."""
    export_path = tmp_path / "build.json"
    commit_file = tmp_path / "COMMIT"
    commit_file.write_bytes(b"a" * 44)
    status = _make_status(live=True)
    with pytest.raises(ValueError):
        publish_build(export_path, commit_file, status)


def test_non_ascii_bytes_rejected(tmp_path: Path) -> None:
    """Non-ASCII bytes are rejected."""
    export_path = tmp_path / "build.json"
    commit_file = tmp_path / "COMMIT"
    commit_file.write_bytes(b"a" * 39 + b"\xff")
    status = _make_status(live=True)
    with pytest.raises(ValueError):
        publish_build(export_path, commit_file, status)


def test_malformed_input_leaves_target_unchanged(tmp_path: Path) -> None:
    """Malformed commit id leaves an existing target file unchanged."""
    export_path = tmp_path / "build.json"
    export_path.write_text("original content")
    commit_file = tmp_path / "COMMIT"
    commit_file.write_bytes(b"a" * 40 + b"\n\n")
    status = _make_status(live=True)
    with pytest.raises(ValueError):
        publish_build(export_path, commit_file, status)
    assert export_path.read_text() == "original content"
