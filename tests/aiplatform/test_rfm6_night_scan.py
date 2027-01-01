"""Tests for scripts/local-coder/night_scan."""

import os
import stat
import sys
from datetime import datetime
from pathlib import Path
from types import ModuleType

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import importlib.util


def _load() -> ModuleType:
    """Load scripts/local-coder/night_scan.py by path."""
    spec = importlib.util.spec_from_file_location(
        "night_scan",
        Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "night_scan.py",
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["night_scan"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def mod():
    """Load the night_scan module."""
    return _load()


def test_due_01_59(mod):
    """due at 01:59 is False (before START_HOUR)."""
    now = datetime(2025, 1, 3, 1, 59)
    assert mod.due("2025-01-02", now) is False


def test_due_02_00(mod):
    """due at 02:00 is True (START_HOUR, different date)."""
    now = datetime(2025, 1, 3, 2, 0)
    assert mod.due("2025-01-02", now) is True


def test_due_04_59(mod):
    """due at 04:59 is True (within range, different date)."""
    now = datetime(2025, 1, 3, 4, 59)
    assert mod.due("2025-01-02", now) is True


def test_due_05_00(mod):
    """due at 05:00 is False (END_HOUR is exclusive)."""
    now = datetime(2025, 1, 3, 5, 0)
    assert mod.due("2025-01-02", now) is False


def test_due_same_date(mod):
    """due returns False when the date matches."""
    now = datetime(2025, 1, 3, 3, 0)
    assert mod.due("2025-01-03", now) is False


def _make_git_creator(tmp_path, repo_dir):
    """Return a fake_git that creates repo_dir when clone is called."""

    def fake_git(args):
        if "clone" in args:
            repo_dir.mkdir(parents=True, exist_ok=True)
        return 0

    return fake_git


def test_scan_returns_bytes(mod, tmp_path):
    """scan returns the bytes the fake container wrote."""
    check_dir = tmp_path / "check"
    source = tmp_path / "source"
    sha = "a" * 40
    data = b"scan result"
    repo_dir = check_dir / "repo"

    def fake_contained(cd, cmd):
        repo_dir.mkdir(exist_ok=True)
        (repo_dir / ".scan.jsonl").write_bytes(data)
        return (True, "ok")

    fake_git = _make_git_creator(tmp_path, repo_dir)

    result = mod.scan(check_dir, source, sha, fake_contained, fake_git)
    assert result == data


def test_scan_command_holds_sha(mod, tmp_path):
    """The command passed to contained holds the sha."""
    check_dir = tmp_path / "check"
    source = tmp_path / "source"
    sha = "b" * 40
    captured_cmd = None
    repo_dir = check_dir / "repo"

    def fake_contained(cd, cmd):
        nonlocal captured_cmd
        captured_cmd = cmd
        repo_dir.mkdir(exist_ok=True)
        (repo_dir / ".scan.jsonl").write_bytes(b"ok")
        return (True, "ok")

    fake_git = _make_git_creator(tmp_path, repo_dir)

    mod.scan(check_dir, source, sha, fake_contained, fake_git)
    assert sha in captured_cmd


def test_scan_folder_gone_after_success(mod, tmp_path):
    """The check_dir folder is gone after a successful scan."""
    check_dir = tmp_path / "check"
    source = tmp_path / "source"
    sha = "c" * 40
    repo_dir = check_dir / "repo"

    def fake_contained(cd, cmd):
        repo_dir.mkdir(exist_ok=True)
        (repo_dir / ".scan.jsonl").write_bytes(b"ok")
        return (True, "ok")

    fake_git = _make_git_creator(tmp_path, repo_dir)

    mod.scan(check_dir, source, sha, fake_contained, fake_git)
    assert not check_dir.exists()


def test_scan_folder_gone_after_failure(mod, tmp_path):
    """The check_dir folder is gone after a failure."""
    check_dir = tmp_path / "check"
    source = tmp_path / "source"
    sha = "d" * 40

    def fake_contained(cd, cmd):
        return (False, "refused")

    def fake_git(args):
        return 0

    with pytest.raises(RuntimeError):
        mod.scan(check_dir, source, sha, fake_contained, fake_git)
    assert not check_dir.exists()


def test_scan_failed_clone(mod, tmp_path):
    """A failed clone raises RuntimeError."""
    check_dir = tmp_path / "check"
    source = tmp_path / "source"
    sha = "e" * 40

    def fake_contained(cd, cmd):
        return (True, "ok")

    def fake_git(args):
        return 1

    with pytest.raises(RuntimeError, match="clone failed"):
        mod.scan(check_dir, source, sha, fake_contained, fake_git)


def test_scan_refused_container(mod, tmp_path):
    """A refused container raises RuntimeError."""
    check_dir = tmp_path / "check"
    source = tmp_path / "source"
    sha = "f" * 40
    repo_dir = check_dir / "repo"

    def fake_contained(cd, cmd):
        return (False, "containment refused")

    def fake_git(args):
        if "clone" in args:
            repo_dir.mkdir(parents=True, exist_ok=True)
        return 0

    with pytest.raises(RuntimeError, match="containment refused"):
        mod.scan(check_dir, source, sha, fake_contained, fake_git)


def test_scan_missing_file(mod, tmp_path):
    """A missing .scan.jsonl raises RuntimeError."""
    check_dir = tmp_path / "check"
    source = tmp_path / "source"
    sha = "g" * 40
    repo_dir = check_dir / "repo"

    def fake_contained(cd, cmd):
        repo_dir.mkdir(exist_ok=True)
        # No .scan.jsonl
        return (True, "ok")

    def fake_git(args):
        if "clone" in args:
            repo_dir.mkdir(parents=True, exist_ok=True)
        return 0

    with pytest.raises(RuntimeError):
        mod.scan(check_dir, source, sha, fake_contained, fake_git)


def test_scan_symlink(mod, tmp_path):
    """A symlink .scan.jsonl raises RuntimeError."""
    check_dir = tmp_path / "check"
    source = tmp_path / "source"
    sha = "h" * 40
    repo_dir = check_dir / "repo"

    def fake_contained(cd, cmd):
        repo_dir.mkdir(exist_ok=True)
        target = repo_dir / ".scan.jsonl"
        target.write_bytes(b"data")
        link = repo_dir / ".scan.jsonl"
        link.unlink()
        link.symlink_to(target)
        return (True, "ok")

    def fake_git(args):
        if "clone" in args:
            repo_dir.mkdir(parents=True, exist_ok=True)
        return 0

    with pytest.raises(RuntimeError):
        mod.scan(check_dir, source, sha, fake_contained, fake_git)


def test_scan_fifo(mod, tmp_path):
    """A FIFO .scan.jsonl raises RuntimeError."""
    check_dir = tmp_path / "check"
    source = tmp_path / "source"
    sha = "i" * 40
    repo_dir = check_dir / "repo"

    def fake_contained(cd, cmd):
        repo_dir.mkdir(exist_ok=True)
        fifo = repo_dir / ".scan.jsonl"
        os.mkfifo(str(fifo))
        return (True, "ok")

    def fake_git(args):
        if "clone" in args:
            repo_dir.mkdir(parents=True, exist_ok=True)
        return 0

    with pytest.raises(RuntimeError):
        mod.scan(check_dir, source, sha, fake_contained, fake_git)


def test_scan_over_size(mod, tmp_path):
    """An over-size .scan.jsonl raises RuntimeError."""
    check_dir = tmp_path / "check"
    source = tmp_path / "source"
    sha = "a" * 40
    big_data = b"x" * (5_000_001)
    repo_dir = check_dir / "repo"

    def fake_contained(cd, cmd):
        repo_dir.mkdir(exist_ok=True)
        (repo_dir / ".scan.jsonl").write_bytes(big_data)
        return (True, "ok")

    def fake_git(args):
        if "clone" in args:
            repo_dir.mkdir(parents=True, exist_ok=True)
        return 0

    with pytest.raises(RuntimeError, match="too large"):
        mod.scan(check_dir, source, sha, fake_contained, fake_git)


def test_scan_bad_sha(mod, tmp_path):
    """A bad sha raises before git runs."""
    check_dir = tmp_path / "check"
    source = tmp_path / "source"
    git_called = False

    def fake_contained(cd, cmd):
        return (True, "ok")

    def fake_git(args):
        nonlocal git_called
        git_called = True
        return 0

    with pytest.raises(RuntimeError, match="bad sha"):
        mod.scan(check_dir, source, "not-a-sha", fake_contained, fake_git)
    assert not git_called


def test_publish_replaces(mod, tmp_path):
    """publish replaces an older file."""
    export_dir = tmp_path / "export"
    scans_dir = export_dir / "scans"
    scans_dir.mkdir(mode=0o750, parents=True)
    dest = scans_dir / "home-ai.jsonl"
    dest.write_bytes(b"old data")

    mod.publish(b"new data", export_dir)
    assert dest.read_bytes() == b"new data"


def test_publish_mode(mod, tmp_path):
    """publish has mode 0o640."""
    export_dir = tmp_path / "export"
    mod.publish(b"data", export_dir)
    dest = export_dir / "scans" / "home-ai.jsonl"
    mode = stat.S_IMODE(os.stat(dest).st_mode)
    assert mode == 0o640


def test_publish_no_temp_file(mod, tmp_path):
    """publish leaves no temporary file."""
    export_dir = tmp_path / "export"
    mod.publish(b"data", export_dir)
    scans_dir = export_dir / "scans"
    for f in scans_dir.iterdir():
        assert f.suffix != ".tmp"
