"""Tests for queue code update, main_ci_green and update_ready (decision su1ag)."""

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

    def test_exact_commands(self, monkeypatch: Any) -> None:
        """Record every argv and keyword set. Assert the exact three commands."""
        calls: list[tuple[list[str], dict[str, Any]]] = []

        def _record(*args: Any, **kwargs: Any) -> Any:
            calls.append((list(args[0]), kwargs))
            return _fake_result(0, "a" * 40)

        monkeypatch.setattr(tq.subprocess, "run", _record)
        worktree = Path("/fake/worktree")
        tq.queue_code_update(worktree)

        assert len(calls) == 3

        # Command 1: fetch
        assert calls[0][0] == [
            "git",
            "-C",
            str(worktree),
            "fetch",
            "-q",
            "origin",
            "+refs/heads/main:refs/remotes/origin/main",
        ]
        assert calls[0][1] == {
            "capture_output": True,
            "text": True,
            "check": False,
            "timeout": 120,
        }

        # Command 2: rev-parse
        assert calls[1][0] == [
            "git",
            "-C",
            str(worktree),
            "rev-parse",
            "refs/remotes/origin/main",
        ]
        assert calls[1][1] == {
            "capture_output": True,
            "text": True,
            "check": False,
            "timeout": 120,
        }

        # Command 3: diff
        assert calls[2][0] == [
            "git",
            "-C",
            str(worktree),
            "diff",
            "--quiet",
            "HEAD",
            "a" * 40,
            "--",
            *tq.CODE_PATHS,
        ]
        assert calls[2][1] == {
            "capture_output": True,
            "text": True,
            "check": False,
            "timeout": 120,
        }

    def test_rev_parse_fails_returns_none(self, monkeypatch: Any) -> None:
        """Returns None when rev-parse fails (code 128) and doesn't run the diff."""
        call_count = 0

        def _record(*args: Any, **kwargs: Any) -> Any:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _fake_result(0)
            # rev-parse fails
            return _fake_result(128)

        monkeypatch.setattr(tq.subprocess, "run", _record)
        worktree = Path("/fake/worktree")
        result = tq.queue_code_update(worktree)
        assert result is None
        # Only 2 calls: fetch and rev-parse, no diff
        assert call_count == 2

    def test_diff_fails_returns_none(self, monkeypatch: Any) -> None:
        """Returns None when diff exits 128."""
        call_count = 0

        def _record(*args: Any, **kwargs: Any) -> Any:
            nonlocal call_count
            call_count += 1
            return _fake_result(128, "a" * 40)

        monkeypatch.setattr(tq.subprocess, "run", _record)
        worktree = Path("/fake/worktree")
        result = tq.queue_code_update(worktree)
        assert result is None

    def test_diff_returns_sha(self, monkeypatch: Any) -> None:
        """Returns sha when diff exits 1 (code 1 means changes)."""
        call_count = 0

        def _record(*args: Any, **kwargs: Any) -> Any:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _fake_result(0)
            if call_count == 2:
                return _fake_result(0, "a" * 40)
            # diff exits 1 (changes detected)
            return _fake_result(1)

        monkeypatch.setattr(tq.subprocess, "run", _record)
        worktree = Path("/fake/worktree")
        result = tq.queue_code_update(worktree)
        assert result == "a" * 40


class TestConstants:
    """Tests for module constants."""

    def test_code_paths(self) -> None:
        """tq.CODE_PATHS == expected value."""
        assert tq.CODE_PATHS == [
            "config/factory/",
            "scripts/local-coder/",
            "src/control_center/data/build_progress.json",
            ":(exclude)scripts/local-coder/tasks/",
            ":(exclude)scripts/local-coder/README.md",
        ]

    def test_update_check_s(self) -> None:
        """tq.UPDATE_CHECK_S == 600."""
        assert tq.UPDATE_CHECK_S == 600


class TestMainCiGreen:
    """Tests for main_ci_green."""

    def test_not_a_list(self) -> None:
        """check_runs is not a list -> False."""
        sha = "a" * 40
        body = b'{"check_runs": {}}'
        fetch = _fake_fetch(body)
        assert tq.main_ci_green(sha, fetch=fetch) is False

    def test_one_ci_completed_no_conclusion(self) -> None:
        """Ci with conclusion None alone is False."""
        sha = "a" * 40
        body = b'{"check_runs": [{"name": "ci", "status": "completed", "conclusion": null}]}'
        fetch = _fake_fetch(body)
        assert tq.main_ci_green(sha, fetch=fetch) is False

    def test_one_ci_queued(self) -> None:
        """Ci with status queued alone is False."""
        sha = "a" * 40
        body = b'{"check_runs": [{"name": "ci", "status": "queued", "conclusion": "success"}]}'
        fetch = _fake_fetch(body)
        assert tq.main_ci_green(sha, fetch=fetch) is False

    def test_success_plus_failure(self) -> None:
        """Success + failure -> False."""
        sha = "a" * 40
        body = (
            b'{"check_runs": '
            b'[{"name": "ci", "status": "completed", "conclusion": "success"}, '
            b'{"name": "ci", "status": "completed", "conclusion": "failure"}]}'
        )
        fetch = _fake_fetch(body)
        assert tq.main_ci_green(sha, fetch=fetch) is False

    def test_success_plus_in_progress(self) -> None:
        """Success + in_progress -> False."""
        sha = "a" * 40
        body = (
            b'{"check_runs": '
            b'[{"name": "ci", "status": "completed", "conclusion": "success"}, '
            b'{"name": "ci", "status": "in_progress", "conclusion": "success"}]}'
        )
        fetch = _fake_fetch(body)
        assert tq.main_ci_green(sha, fetch=fetch) is False

    def test_fetch_url(self) -> None:
        """The fetch receives exactly tq.CI_CHECKS_URL.format(sha=sha)."""
        sha = "a" * 40
        received_url = None

        def _record(url: str) -> bytes:
            nonlocal received_url
            received_url = url
            return (
                b'{"check_runs": [{"name": "ci", "status": "completed", "conclusion": "success"}]}'
            )

        fetch = _record
        tq.main_ci_green(sha, fetch=fetch)
        assert received_url == tq.CI_CHECKS_URL.format(sha=sha)


class TestUpdateReady:
    """Tests for update_ready."""

    def test_update_and_ci_green(self, monkeypatch: Any) -> None:
        """Returns the sha when there is an update and CI is green."""
        monkeypatch.setattr(tq, "queue_code_update", lambda w: "a" * 40)
        monkeypatch.setattr(tq, "main_ci_green", lambda sha: True)
        worktree = Path("/fake/worktree")
        result = tq.update_ready(worktree)
        assert result == "a" * 40

    def test_no_update(self, monkeypatch: Any) -> None:
        """None when there is no update (and main_ci_green is not called)."""
        monkeypatch.setattr(tq, "queue_code_update", lambda w: None)
        ci_green_called = False

        def _ci_green(sha: str) -> bool:
            nonlocal ci_green_called
            ci_green_called = True
            return True

        monkeypatch.setattr(tq, "main_ci_green", _ci_green)
        worktree = Path("/fake/worktree")
        result = tq.update_ready(worktree)
        assert result is None
        assert not ci_green_called

    def test_ci_not_green(self, monkeypatch: Any) -> None:
        """None when CI is not green."""
        monkeypatch.setattr(tq, "queue_code_update", lambda w: "a" * 40)
        monkeypatch.setattr(tq, "main_ci_green", lambda sha: False)
        worktree = Path("/fake/worktree")
        result = tq.update_ready(worktree)
        assert result is None


class TestSameCodeCommits:
    """Tests for same_code_commits."""

    def test_parent_excluded_when_new_path_differs(self, monkeypatch: Any) -> None:
        """Parent is excluded when the new build_progress.json path differs."""
        tip = "a" * 40
        parent = "b" * 40
        worktree = Path("/fake/worktree")
        calls: list[tuple[list[str], dict[str, Any]]] = []

        def _record(*args: Any, **kwargs: Any) -> Any:
            calls.append((list(args[0]), kwargs))
            cmd = args[0]
            if cmd[3] == "rev-list":
                return _fake_result(0, f"{tip}\n{parent}\n")
            # diff command
            try:
                dash_idx = cmd.index("--")
                paths_after_dash = cmd[dash_idx + 1 :]
                if "src/control_center/data/build_progress.json" in paths_after_dash:
                    return _fake_result(1)
            except ValueError:
                pass
            return _fake_result(0)

        monkeypatch.setattr(tq.subprocess, "run", _record)
        result = tq.same_code_commits(worktree, tip)

        # Parent should not be in result because diff returned 1 (changes)
        assert result == [tip]
        # Verify the diff call had the literal build_progress.json path
        diff_calls = [c for c in calls if c[0][3] == "diff"]
        assert len(diff_calls) == 1
        cmd = diff_calls[0][0]
        assert cmd[3:7] == ["diff", "--quiet", parent, tip]
        dash_idx = cmd.index("--")
        paths_after_dash = cmd[dash_idx + 1 :]
        assert "src/control_center/data/build_progress.json" in paths_after_dash
        # Verify the exclusion for tasks is present
        assert ":(exclude)scripts/local-coder/tasks/" in paths_after_dash
        # No real git, network, or credential access
        for call_args, _ in calls:
            assert call_args[0] == "git"
