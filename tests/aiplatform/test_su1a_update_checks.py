"""Tests for queue code update checks (decision su1a)."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from typing import Any

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def _fake_result(returncode: int, stdout: str = "", stderr: str = "") -> Any:
    """Build a subprocess.CompletedProcess-like object."""
    return SimpleNamespace(
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


def _fake_fetch(body: bytes) -> Any:
    """Return a callable that returns *body*."""
    return lambda url: body


class TestQueueCodeUpdate:
    """Tests for queue_code_update."""

    def test_diff_exit_1_returns_sha(self, tmp_path: Path, monkeypatch: Any) -> None:
        """Diff exit 1 returns the sha."""
        sha = "a" * 40
        calls: list[list[str]] = []

        def fake_run(cmd: list[str], **kwargs: Any) -> Any:
            calls.append(cmd)
            if "fetch" in cmd:
                return _fake_result(0)
            if "rev-parse" in cmd:
                return _fake_result(0, stdout=sha + "\n")
            if "diff" in cmd:
                return _fake_result(1)
            return _fake_result(0)

        monkeypatch.setattr("subprocess.run", fake_run)
        worktree = tmp_path / "wt"
        worktree.mkdir()
        result = tq.queue_code_update(worktree)
        assert result == sha

    def test_diff_exit_0_returns_none(self, tmp_path: Path, monkeypatch: Any) -> None:
        """Diff exit 0 returns None."""
        sha = "b" * 40

        def fake_run(cmd: list[str], **kwargs: Any) -> Any:
            if "fetch" in cmd:
                return _fake_result(0)
            if "rev-parse" in cmd:
                return _fake_result(0, stdout=sha + "\n")
            if "diff" in cmd:
                return _fake_result(0)
            return _fake_result(0)

        monkeypatch.setattr("subprocess.run", fake_run)
        worktree = tmp_path / "wt"
        worktree.mkdir()
        result = tq.queue_code_update(worktree)
        assert result is None

    def test_failed_fetch_returns_none(self, tmp_path: Path, monkeypatch: Any) -> None:
        """A failed fetch returns None without running diff."""

        def fake_run(cmd: list[str], **kwargs: Any) -> Any:
            if "fetch" in cmd:
                return _fake_result(1)
            return _fake_result(0)

        monkeypatch.setattr("subprocess.run", fake_run)
        worktree = tmp_path / "wt"
        worktree.mkdir()
        result = tq.queue_code_update(worktree)
        assert result is None

    def test_diff_contains_code_paths(self, tmp_path: Path, monkeypatch: Any) -> None:
        """The diff command contains every entry of CODE_PATHS."""
        sha = "c" * 40
        diff_cmd: list[str] | None = None

        def fake_run(cmd: list[str], **kwargs: Any) -> Any:
            nonlocal diff_cmd
            if "fetch" in cmd:
                return _fake_result(0)
            if "rev-parse" in cmd:
                return _fake_result(0, stdout=sha + "\n")
            if "diff" in cmd:
                diff_cmd = cmd
                return _fake_result(1)
            return _fake_result(0)

        monkeypatch.setattr("subprocess.run", fake_run)
        worktree = tmp_path / "wt"
        worktree.mkdir()
        tq.queue_code_update(worktree)
        assert diff_cmd is not None
        for path_entry in tq.CODE_PATHS:
            assert path_entry in diff_cmd


class TestMainCiGreen:
    """Tests for main_ci_green."""

    def test_completed_success_returns_true(self, monkeypatch: Any) -> None:
        """Completed success returns True."""
        sha = "d" * 40
        body = b'{"check_runs": [{"name": "ci", "status": "completed", "conclusion": "success"}]}'
        fetch = _fake_fetch(body)
        result = tq.main_ci_green(sha, fetch=fetch)
        assert result is True

    def test_in_progress_returns_false(self, monkeypatch: Any) -> None:
        """In progress returns False."""
        sha = "e" * 40
        body = b'{"check_runs": [{"name": "ci", "status": "in_progress", "conclusion": null}]}'
        fetch = _fake_fetch(body)
        result = tq.main_ci_green(sha, fetch=fetch)
        assert result is False

    def test_failure_returns_false(self, monkeypatch: Any) -> None:
        """Failure returns False."""
        sha = "f" * 40
        body = b'{"check_runs": [{"name": "ci", "status": "completed", "conclusion": "failure"}]}'
        fetch = _fake_fetch(body)
        result = tq.main_ci_green(sha, fetch=fetch)
        assert result is False

    def test_empty_list_returns_false(self, monkeypatch: Any) -> None:
        """An empty list returns False."""
        sha = "g" * 40
        body = b'{"check_runs": []}'
        fetch = _fake_fetch(body)
        result = tq.main_ci_green(sha, fetch=fetch)
        assert result is False

    def test_second_ci_entry_failed_returns_false(self, monkeypatch: Any) -> None:
        """A second ci entry that failed returns False."""
        sha = "h" * 40
        body = (
            b'{"check_runs": [{'
            b'"name": "ci", "status": "completed", "conclusion": "success"}, '
            b'{"name": "ci", "status": "completed", "conclusion": "failure"}]}'
        )
        fetch = _fake_fetch(body)
        result = tq.main_ci_green(sha, fetch=fetch)
        assert result is False

    def test_invalid_json_returns_false(self, monkeypatch: Any) -> None:
        """Invalid JSON returns False."""
        sha = "i" * 40
        body = b"not json"
        fetch = _fake_fetch(body)
        result = tq.main_ci_green(sha, fetch=fetch)
        assert result is False

    def test_fetch_raises_returns_false(self, monkeypatch: Any) -> None:
        """A fetch that raises returns False."""
        sha = "j" * 40

        def fake_fetch(url: str) -> bytes:
            raise ConnectionError("nope")

        result = tq.main_ci_green(sha, fetch=fake_fetch)
        assert result is False

    def test_39_char_sha_returns_false_no_fetch(self, monkeypatch: Any) -> None:
        """A 39-character sha (no fetch made) returns False."""
        sha = "k" * 39
        fetch_called = False

        def fake_fetch(url: str) -> bytes:
            nonlocal fetch_called
            fetch_called = True
            return b"{}"

        result = tq.main_ci_green(sha, fetch=fake_fetch)
        assert result is False
        assert not fetch_called
