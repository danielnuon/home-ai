"""Tests for queue code update fixes (decision su1af)."""

import importlib.util
from pathlib import Path
from subprocess import TimeoutExpired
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


class TestQueueCodeUpdateTimeouts:
    """Tests for queue_code_update exception handling."""

    def test_timeout_on_fetch_returns_none(self, tmp_path: Path, monkeypatch: Any) -> None:
        """TimeoutExpired on fetch returns None."""

        def fake_run(cmd: list[str], **kwargs: Any) -> Any:
            if "fetch" in cmd:
                raise TimeoutExpired(cmd, 120)
            return _fake_result(0)

        monkeypatch.setattr("subprocess.run", fake_run)
        worktree = tmp_path / "wt"
        worktree.mkdir()
        result = tq.queue_code_update(worktree)
        assert result is None

    def test_timeout_on_diff_returns_none(self, tmp_path: Path, monkeypatch: Any) -> None:
        """TimeoutExpired on diff returns None."""
        sha = "a" * 40

        def fake_run(cmd: list[str], **kwargs: Any) -> Any:
            if "fetch" in cmd:
                return _fake_result(0)
            if "rev-parse" in cmd:
                return _fake_result(0, stdout=sha + "\n")
            if "diff" in cmd:
                raise TimeoutExpired(cmd, 120)
            return _fake_result(0)

        monkeypatch.setattr("subprocess.run", fake_run)
        worktree = tmp_path / "wt"
        worktree.mkdir()
        result = tq.queue_code_update(worktree)
        assert result is None


class TestMainCiGreenExceptions:
    """Tests for main_ci_green exception handling and edge cases."""

    def test_fetch_raises_valueerror_returns_false(self, monkeypatch: Any) -> None:
        """A fetch that raises ValueError returns False."""
        sha = "a" * 40

        def fake_fetch(url: str) -> bytes:
            raise ValueError("bad")

        result = tq.main_ci_green(sha, fetch=fake_fetch)
        assert result is False

    def test_json_list_returns_false(self, monkeypatch: Any) -> None:
        """A JSON list (not a dict) returns False."""
        sha = "b" * 40
        body = b"[]"
        fetch = _fake_fetch(body)
        result = tq.main_ci_green(sha, fetch=fetch)
        assert result is False

    def test_check_runs_with_non_dict_entry_returns_false(self, monkeypatch: Any) -> None:
        """A check_runs entry that is not a dict is skipped."""
        sha = "c" * 40
        body = b'{"check_runs": ["x"]}'
        fetch = _fake_fetch(body)
        result = tq.main_ci_green(sha, fetch=fetch)
        assert result is False

    def test_success_plus_in_progress_returns_false(self, monkeypatch: Any) -> None:
        """A success plus an in-progress ci entry returns False."""
        sha = "d" * 40
        body = (
            b'{"check_runs": ['
            b'{"name": "ci", "status": "completed", "conclusion": "success"}, '
            b'{"name": "ci", "status": "in_progress", "conclusion": null}]}'
        )
        fetch = _fake_fetch(body)
        result = tq.main_ci_green(sha, fetch=fetch)
        assert result is False

    def test_success_with_other_name_failed_returns_true(self, monkeypatch: Any) -> None:
        """One success ci entry with another name failed returns True."""
        sha = "e" * 40
        body = (
            b'{"check_runs": ['
            b'{"name": "ci", "status": "completed", "conclusion": "success"}, '
            b'{"name": "lint", "status": "completed", "conclusion": "failure"}]}'
        )
        fetch = _fake_fetch(body)
        result = tq.main_ci_green(sha, fetch=fetch)
        assert result is True


class TestDefaultFetchUserAgent:
    """Tests for the default fetch User-Agent header."""

    def test_default_fetch_sends_user_agent(self, monkeypatch: Any) -> None:
        """Calling the default fetch with urlopen monkeypatched sends a Request with User-Agent."""
        sha = "f" * 40
        captured_req = None

        def fake_urlopen(req, timeout: int = 20) -> Any:
            nonlocal captured_req
            captured_req = req
            return SimpleNamespace(
                read=lambda: (
                    b'{"check_runs": [{"name": "ci", '
                    b'"status": "completed", "conclusion": "success"}]}'
                )
            )

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        result = tq.main_ci_green(sha)
        assert result is True
        assert captured_req is not None
        assert captured_req.headers.get("User-agent") == "home-ai-queue"
