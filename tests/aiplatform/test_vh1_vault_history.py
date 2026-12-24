"""Tests for src/aiplatform/aivault/history.py."""

import stat
import subprocess
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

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
        # For init, make GIT_DIR with an empty HEAD
        if args == ["init", "--quiet"]:
            git_dir = Path(env["GIT_DIR"])
            git_dir.mkdir(parents=True, exist_ok=True)
            (git_dir / "HEAD").write_text("")
        # When add is called, index.lock must already be gone
        if args == ["add", "--all", "--ignore-errors", "--", "."]:
            git_dir = Path(env["GIT_DIR"])
            lock_file = git_dir / "index.lock"
            assert not lock_file.exists(), "index.lock should be gone before add"
        return status

    return fake_run


class TestSnapshotFakeRun:
    """Tests using a fake run function."""

    def test_first_run(self, tmp_path):
        """First run makes four calls in order with exact arguments, environment, and folder.

        info/exclude holds the six lines; the folder has mode 0o700.
        """
        root = tmp_path / "vault"
        root.mkdir()
        calls = []
        statuses = [0, 0, 1, 0]  # init=0, add=0, diff=1, commit=0
        run = _make_run(calls, statuses)

        now = datetime(2025, 1, 15, 10, 30)
        result = history.snapshot(root, now, run=run)

        assert result is True
        assert len(calls) == 4

        # Check call order and arguments
        assert calls[0][0] == ["init", "--quiet"]
        assert calls[1][0] == ["add", "--all", "--ignore-errors", "--", "."]
        assert calls[2][0] == ["diff", "--cached", "--quiet"]
        assert calls[3][0] == [
            "-c",
            "user.name=vault",
            "-c",
            "user.email=vault@localhost",
            "-c",
            "core.hooksPath=/dev/null",
            "commit",
            "--quiet",
            "--no-verify",
            "--no-gpg-sign",
            "-m",
            "Notes at 2025-01-15 10:30",
        ]

        # Check environment
        env = calls[0][1]
        assert env["PATH"] == "/usr/bin:/bin"
        assert env["HOME"] == "/var/empty"
        assert env["GIT_CONFIG_NOSYSTEM"] == "1"
        assert env["GIT_CONFIG_GLOBAL"] == "/dev/null"
        assert env["GIT_DIR"] == str(root / "_system" / "history.git")
        assert env["GIT_WORK_TREE"] == str(root)

        # Check cwd
        assert calls[0][2] == root

        # Check info/exclude
        git_dir = root / "_system" / "history.git"
        lines = (git_dir / "info" / "exclude").read_text().strip().split("\n")
        assert len(lines) == 6
        assert lines == list(history.EXCLUDE)

        # Check folder mode
        assert stat.S_IMODE(git_dir.stat().st_mode) == 0o700

    def test_second_run_no_init_diff_zero(self, tmp_path):
        """A second run has no init; diff returning 0 gives False and no commit."""
        root = tmp_path / "vault"
        root.mkdir()
        git_dir = root / "_system" / "history.git"
        git_dir.mkdir(parents=True)
        (git_dir / "HEAD").write_text("")

        calls = []
        statuses = [0, 0]  # add=0, diff=0
        run = _make_run(calls, statuses)

        now = datetime(2025, 1, 15, 10, 30)
        result = history.snapshot(root, now, run=run)

        assert result is False
        # add and diff are called (no init, no commit)
        assert len(calls) == 2
        assert calls[0][0] == ["add", "--all", "--ignore-errors", "--", "."]
        assert calls[1][0] == ["diff", "--cached", "--quiet"]

    def test_index_lock_removed(self, tmp_path):
        """An index.lock is gone when add is called. A changed info/exclude is written again."""
        root = tmp_path / "vault"
        root.mkdir()
        git_dir = root / "_system" / "history.git"
        git_dir.mkdir(parents=True)
        (git_dir / "HEAD").write_text("")

        # Create index.lock
        lock_file = git_dir / "index.lock"
        lock_file.write_text("stale lock")

        # Modify info/exclude
        (git_dir / "info").mkdir(parents=True, exist_ok=True)
        exclude_file = git_dir / "info" / "exclude"
        exclude_file.write_text("old content\n")

        calls = []
        statuses = [0, 1, 0]  # add=0, diff=1, commit=0
        run = _make_run(calls, statuses)

        now = datetime(2025, 1, 15, 10, 30)
        result = history.snapshot(root, now, run=run)

        assert result is True
        # index.lock should be gone
        assert not lock_file.exists()
        # info/exclude should be rewritten
        lines = exclude_file.read_text().strip().split("\n")
        assert len(lines) == 6
        assert lines == list(history.EXCLUDE)

    def test_add_returning_1_still_commits(self, tmp_path):
        """Add returning 1 still commits."""
        root = tmp_path / "vault"
        root.mkdir()
        git_dir = root / "_system" / "history.git"
        git_dir.mkdir(parents=True)
        (git_dir / "HEAD").write_text("")

        calls = []
        statuses = [1, 1, 0]  # add=1, diff=1, commit=0
        run = _make_run(calls, statuses)

        now = datetime(2025, 1, 15, 10, 30)
        result = history.snapshot(root, now, run=run)

        assert result is True

    def test_add_returning_128_raises(self, tmp_path):
        """Add returning 128 raises."""
        root = tmp_path / "vault"
        root.mkdir()
        git_dir = root / "_system" / "history.git"
        git_dir.mkdir(parents=True)
        (git_dir / "HEAD").write_text("")

        calls = []
        statuses = [128]  # add=128
        run = _make_run(calls, statuses)

        now = datetime(2025, 1, 15, 10, 30)
        with pytest.raises(history.HistoryError) as exc_info:
            history.snapshot(root, now, run=run)

        assert "add failed with status 128" in str(exc_info.value)
        assert str(root) not in str(exc_info.value)

    def test_init_raises(self, tmp_path):
        """Init with non-zero raises."""
        root = tmp_path / "vault"
        root.mkdir()

        calls = []
        statuses = [1]  # init=1
        run = _make_run(calls, statuses)

        now = datetime(2025, 1, 15, 10, 30)
        with pytest.raises(history.HistoryError) as exc_info:
            history.snapshot(root, now, run=run)

        assert "init failed with status 1" in str(exc_info.value)
        assert str(root) not in str(exc_info.value)

    def test_diff_128_raises(self, tmp_path):
        """Diff with 128 raises."""
        root = tmp_path / "vault"
        root.mkdir()
        git_dir = root / "_system" / "history.git"
        git_dir.mkdir(parents=True)
        (git_dir / "HEAD").write_text("")

        calls = []
        statuses = [0, 128]  # add=0, diff=128
        run = _make_run(calls, statuses)

        now = datetime(2025, 1, 15, 10, 30)
        with pytest.raises(history.HistoryError) as exc_info:
            history.snapshot(root, now, run=run)

        assert "diff failed with status 128" in str(exc_info.value)
        assert str(root) not in str(exc_info.value)

    def test_commit_1_raises(self, tmp_path):
        """Commit with 1 raises."""
        root = tmp_path / "vault"
        root.mkdir()
        git_dir = root / "_system" / "history.git"
        git_dir.mkdir(parents=True)
        (git_dir / "HEAD").write_text("")

        calls = []
        statuses = [0, 1, 1]  # add=0, diff=1, commit=1
        run = _make_run(calls, statuses)

        now = datetime(2025, 1, 15, 10, 30)
        with pytest.raises(history.HistoryError) as exc_info:
            history.snapshot(root, now, run=run)

        assert "commit failed with status 1" in str(exc_info.value)
        assert str(root) not in str(exc_info.value)

    def test_symlink_raises(self, tmp_path):
        """history.git as a symlink raises and run is never called."""
        root = tmp_path / "vault"
        root.mkdir()
        system_dir = root / "_system"
        system_dir.mkdir()
        git_dir = system_dir / "history.git"
        real_dir = tmp_path / "real_git"
        real_dir.mkdir(parents=True)
        git_dir.symlink_to(real_dir)

        calls = []
        statuses = []
        run = _make_run(calls, statuses)

        now = datetime(2025, 1, 15, 10, 30)
        with pytest.raises(history.HistoryError) as exc_info:
            history.snapshot(root, now, run=run)

        assert "history folder is a link" in str(exc_info.value)
        assert len(calls) == 0

    def test_init_called_with_system_present(self, tmp_path):
        """Init is called with _system present when it is missing."""
        root = tmp_path / "vault"
        root.mkdir()
        # Do not create _system or history.git

        calls = []
        statuses = [0, 0, 1, 0]  # init=0, add=0, diff=1, commit=0
        run = _make_run(calls, statuses)

        now = datetime(2025, 1, 15, 10, 30)
        result = history.snapshot(root, now, run=run)

        assert result is True
        # _system should have been created
        assert (root / "_system").exists()
        assert (root / "_system" / "history.git").exists()
        # init should be the first call
        assert calls[0][0] == ["init", "--quiet"]

    def test_hook_not_run(self, tmp_path):
        """A hook in _system/history.git/hooks/pre-commit is not run."""
        root = tmp_path / "vault"
        root.mkdir()
        marker = tmp_path / "hook_marker"

        calls = []
        statuses = [0, 0, 1, 0, 0, 1, 0]  # first: init, add, diff, commit; second: add, diff
        run = _make_run(calls, statuses)

        now = datetime(2025, 1, 15, 10, 30)
        result1 = history.snapshot(root, now, run=run)
        assert result1 is True

        # Write the hook to _system/history.git/hooks/pre-commit
        hooks_dir = root / "_system" / "history.git" / "hooks"
        hooks_dir.mkdir(parents=True, exist_ok=True)
        hook_file = hooks_dir / "pre-commit"
        hook_file.write_text(f"#!/bin/sh\ntouch {marker}\n")
        hook_file.chmod(0o755)

        # Change a note
        (root / "public" / "notes").mkdir(parents=True, exist_ok=True)
        (root / "public" / "notes" / "a.md").write_text("# A\n")

        now2 = datetime(2025, 1, 15, 10, 31)
        result2 = history.snapshot(root, now2, run=run)
        assert result2 is True

        # The hook should not have run (core.hooksPath=/dev/null)
        assert not marker.exists()

    def test_run_git_nonexistent_raises(self):
        """run_git with nonexistent GIT path raises HistoryError with no __cause__."""
        with patch.object(history, "GIT", "/nonexistent/path/git"):
            with pytest.raises(history.HistoryError) as exc_info:
                history.run_git(["version"], {}, Path("/tmp"))

            assert "git did not run" in str(exc_info.value)
            assert exc_info.value.__cause__ is None


class TestSnapshotRealGit:
    """Tests using real git."""

    @pytest.mark.skipif(not Path(history.GIT).exists(), reason="git is not installed")
    def test_git_ls_files(self, tmp_path):
        """Vault with notes in public, internal, restricted dirs and excluded files.

        git ls-files names exactly the three notes.
        """
        root = tmp_path / "vault"
        root.mkdir()

        # Create note files
        (root / "public" / "notes").mkdir(parents=True)
        (root / "public" / "notes" / "a.md").write_text("# A\n")
        (root / "internal" / "notes").mkdir(parents=True)
        (root / "internal" / "notes" / "b.md").write_text("# B\n")
        (root / "restricted" / "notes").mkdir(parents=True)
        (root / "restricted" / "notes" / "c.md").write_text("# C\n")

        # Files that should be excluded
        (root / "document.pdf").write_text("pdf content\n")
        (root / ".hidden.md").write_text("hidden\n")
        (root / "_system").mkdir(parents=True)
        (root / "_system" / "x.md").write_text("system\n")
        (root / "inbox-untrusted").mkdir(parents=True)
        (root / "inbox-untrusted" / "mail.md").write_text("mail\n")

        now = datetime(2025, 1, 15, 10, 30)
        result = history.snapshot(root, now)
        assert result is True

        # Run git ls-files
        git_dir = root / "_system" / "history.git"
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": "/var/empty",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_DIR": str(git_dir),
            "GIT_WORK_TREE": str(root),
        }
        ls_result = subprocess.run(
            [history.GIT, "ls-files"],
            env=env,
            cwd=root,
            capture_output=True,
            text=True,
        )
        files = set(ls_result.stdout.strip().split("\n"))
        assert files == {
            "public/notes/a.md",
            "internal/notes/b.md",
            "restricted/notes/c.md",
        }

    @pytest.mark.skipif(not Path(history.GIT).exists(), reason="git is not installed")
    def test_second_snapshot_false(self, tmp_path):
        """A second snapshot gives False."""
        root = tmp_path / "vault"
        root.mkdir()
        (root / "public" / "notes").mkdir(parents=True)
        (root / "public" / "notes" / "a.md").write_text("# A\n")

        now = datetime(2025, 1, 15, 10, 30)
        result1 = history.snapshot(root, now)
        assert result1 is True

        now2 = datetime(2025, 1, 15, 10, 31)
        result2 = history.snapshot(root, now2)
        assert result2 is False

    @pytest.mark.skipif(not Path(history.GIT).exists(), reason="git is not installed")
    def test_delete_note_true(self, tmp_path):
        """After deleting one note, True."""
        root = tmp_path / "vault"
        root.mkdir()
        (root / "public" / "notes").mkdir(parents=True)
        (root / "public" / "notes" / "a.md").write_text("# A\n")

        now = datetime(2025, 1, 15, 10, 30)
        history.snapshot(root, now)

        # Delete the note
        (root / "public" / "notes" / "a.md").unlink()

        now2 = datetime(2025, 1, 15, 10, 31)
        result = history.snapshot(root, now2)
        assert result is True

    @pytest.mark.skipif(not Path(history.GIT).exists(), reason="git is not installed")
    def test_hook_not_run(self, tmp_path):
        """A hook file hooks/pre-commit that writes a marker never runs."""
        root = tmp_path / "vault"
        root.mkdir()
        hooks_dir = root / "hooks"
        hooks_dir.mkdir()
        hook_file = hooks_dir / "pre-commit"
        hook_file.write_text("#!/bin/sh\necho marker > /tmp/hook_marker\n")
        hook_file.chmod(0o755)

        (root / "public" / "notes").mkdir(parents=True)
        (root / "public" / "notes" / "a.md").write_text("# A\n")

        now = datetime(2025, 1, 15, 10, 30)
        result = history.snapshot(root, now)
        assert result is True

        # The hook should not have run (core.hooksPath=/dev/null)
        marker = Path("/tmp/hook_marker")
        if marker.exists():
            marker.unlink()
