"""Tests for rejecting unsafe note history metadata locations."""

import stat
from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.aivault import history


def _make_run(calls, statuses):
    """Create a fake run function that records calls and returns chosen statuses."""
    call_index = 0

    def fake_run(args, env, cwd):
        nonlocal call_index
        calls.append((list(args), dict(env), cwd))
        status = statuses[call_index] if call_index < len(statuses) else 0
        call_index += 1
        if args == ["init", "--quiet"]:
            git_dir = Path(env["GIT_DIR"])
            git_dir.mkdir(parents=True, exist_ok=True)
            (git_dir / "HEAD").write_text("")
        if args == ["add", "--all", "--ignore-errors", "--", "."]:
            git_dir = Path(env["GIT_DIR"])
            lock_file = git_dir / "index.lock"
            assert not lock_file.exists(), "index.lock should be gone before add"
        return status

    return fake_run


def _setup_git_dir(root: Path) -> Path:
    """Create _system/history.git with HEAD and mode 0o700."""
    git_dir = root / "_system" / "history.git"
    git_dir.mkdir(parents=True, exist_ok=True)
    git_dir.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(git_dir.parent, stat.S_IRWXU)
    os.chmod(git_dir, stat.S_IRWXU)
    (git_dir / "HEAD").write_text("")
    return git_dir


import os


class TestPrivateSymlinks:
    """Reject unsafe note history metadata locations before git is called."""

    @pytest.mark.parametrize(
        "link_target,link_path",
        [
            pytest.param("other_temp", "_system", id="system_is_symlink"),
            pytest.param("other_temp", "history.git", id="git_dir_is_symlink"),
            pytest.param("other_temp", "history.git/info", id="info_is_symlink"),
            pytest.param("other_temp", "history.git/info/exclude", id="exclude_is_symlink"),
            pytest.param("other_temp", "history.git/HEAD", id="head_is_symlink"),
        ],
    )
    def test_symlink_refused(self, tmp_path, link_target, link_path):
        """A symlink at a metadata location raises HistoryError before git is called."""
        root = tmp_path / "vault"
        root.mkdir()
        other = tmp_path / "other"
        other.mkdir()

        # Build the full path relative to root
        parts = link_path.split("/")
        link_path_obj = root / parts[0]
        for part in parts[1:]:
            link_path_obj = link_path_obj / part

        # Create parent directories as private where needed
        parent = link_path_obj.parent
        if not parent.exists():
            parent.mkdir(parents=True, exist_ok=True)
            os.chmod(parent, stat.S_IRWXU)

        # Create HEAD file for paths below history.git
        git_dir = root / "_system" / "history.git"
        if "history.git" in link_path:
            git_dir.mkdir(parents=True, exist_ok=True)
            os.chmod(git_dir, stat.S_IRWXU)
            (git_dir / "HEAD").write_text("")

        # Create the symlink
        fake_target = tmp_path / link_target
        fake_target.mkdir(exist_ok=True)
        link_path_obj.symlink_to(fake_target)

        calls = []
        statuses = [0, 0, 1, 0]
        run = _make_run(calls, statuses)

        now = datetime(2025, 1, 15, 10, 30, tzinfo=UTC)
        with pytest.raises(history.HistoryError) as exc_info:
            history.snapshot(root, now, run=run)

        # No git calls should have been made
        assert len(calls) == 0

        # Exception must not contain a path or filename marker
        exc_msg = str(exc_info.value)
        assert str(root) not in exc_msg
        assert "vault" not in exc_msg

        # Verify other folder and files are unchanged
        assert other.exists()
        if link_path == "history.git/info":
            # info was a symlink, but the target should still exist
            assert fake_target.exists()
        elif link_path == "history.git/info/exclude":
            # exclude was a symlink, but the target should still exist
            assert fake_target.exists()
        elif link_path == "history.git/HEAD":
            # HEAD was a symlink, but the target should still exist
            assert fake_target.exists()
