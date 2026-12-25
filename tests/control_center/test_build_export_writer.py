"""Tests for build_export.publish_build (decision 230)."""

import json
import os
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


def test_symlink_parent_raises(tmp_path: Path) -> None:
    """A symlink parent raises ValueError without writing."""
    export_path = tmp_path / "build.json"
    export_path.write_text("old content")
    commit_file = tmp_path / "COMMIT"
    commit_file.write_text(COMMIT_SHA)
    status = _make_status(live=True)
    symlink_parent = tmp_path / "symlink_parent"
    symlink_parent.symlink_to(tmp_path)
    bad_path = symlink_parent / "build.json"
    with pytest.raises(ValueError):
        publish_build(bad_path, commit_file, status)
    assert export_path.read_text() == "old content"


def test_replace_oserror_preserves_previous_and_removes_temp(tmp_path: Path) -> None:
    """Path.replace raising OSError preserves previous bytes and removes temp."""
    export_path = tmp_path / "build.json"
    export_path.write_text("old content")
    commit_file = tmp_path / "COMMIT"
    commit_file.write_text(COMMIT_SHA)
    status = _make_status(live=True)

    def failing_replace(self: Path, target: Path) -> None:
        raise OSError("replace failed")

    with pytest.raises(OSError, match="replace failed"), pytest.MonkeyPatch.context() as mp:
        mp.setattr(Path, "replace", failing_replace)
        publish_build(export_path, commit_file, status)

    assert export_path.read_text() == "old content"
    tmp_files = list(tmp_path.glob("*.tmp"))
    assert len(tmp_files) == 0


def test_json_dump_oserror_removes_temp(tmp_path: Path) -> None:
    """json.dump raising OSError removes the temp file."""
    export_path = tmp_path / "build.json"
    commit_file = tmp_path / "COMMIT"
    commit_file.write_text(COMMIT_SHA)
    status = _make_status(live=True)

    def failing_dump(obj: object, fp: object, *args: object, **kwargs: object) -> None:
        raise OSError("dump failed")

    with pytest.raises(OSError, match="dump failed"), pytest.MonkeyPatch.context() as mp:
        mp.setattr(json, "dump", failing_dump)
        publish_build(export_path, commit_file, status)

    tmp_files = list(tmp_path.glob("*.tmp"))
    assert len(tmp_files) == 0


def test_export_file_is_readable_by_others(tmp_path: Path) -> None:
    """After a successful publish the export file has mode 0o644."""
    export_path = tmp_path / "build.json"
    commit_file = tmp_path / "COMMIT"
    commit_file.write_text(COMMIT_SHA)
    status = _make_status(live=True)
    publish_build(export_path, commit_file, status)
    import stat as stat_module

    assert stat_module.S_IMODE(export_path.stat().st_mode) == 0o644


def test_export_file_is_readable_by_others_with_restrictive_umask(tmp_path: Path) -> None:
    """Even with umask 0o077 the export file has mode 0o644."""
    export_path = tmp_path / "build.json"
    commit_file = tmp_path / "COMMIT"
    commit_file.write_text(COMMIT_SHA)
    status = _make_status(live=True)
    old_umask = os.umask(0o077)
    try:
        publish_build(export_path, commit_file, status)
    finally:
        os.umask(old_umask)
    import stat as stat_module

    assert stat_module.S_IMODE(export_path.stat().st_mode) == 0o644


def test_chmod_oserror_preserves_bytes_and_removes_temp(tmp_path: Path) -> None:
    """When chmod raises OSError the error propagates, bytes are unchanged and no *.tmp is left."""
    export_path = tmp_path / "build.json"
    export_path.write_text("old content")
    commit_file = tmp_path / "COMMIT"
    commit_file.write_text(COMMIT_SHA)
    status = _make_status(live=True)

    def failing_chmod(self, mode: int) -> None:
        raise OSError("chmod failed")

    with pytest.raises(OSError, match="chmod failed"), pytest.MonkeyPatch.context() as mp:
        mp.setattr(Path, "chmod", failing_chmod)
        publish_build(export_path, commit_file, status)

    assert export_path.read_text() == "old content"
    tmp_files = list(tmp_path.glob("*.tmp"))
    assert len(tmp_files) == 0
