"""Tests for pf1g: _base_sha helper and preflight using it."""

import importlib.util
import sys
from pathlib import Path
from subprocess import TimeoutExpired
from typing import Any

import pytest

_DIR = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"


@pytest.fixture(autouse=True)
def _setup_task_queue(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    # Insert a fake run module so run_contained can be called without docker
    _fake_run = type(
        "run",
        (),
        {
            "IMAGE": "fake-image",
            "TASKS": tmp_path / "work",
            "run_args": lambda *a: [],
            "proxy_problems": lambda *a: [],
        },
    )
    monkeypatch.setitem(sys.modules, "run", _fake_run)

    _SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
    assert _SPEC is not None and _SPEC.loader is not None
    tq = importlib.util.module_from_spec(_SPEC)
    _SPEC.loader.exec_module(tq)
    return tq


# ---------------------------------------------------------------------------
# _base_sha
# ---------------------------------------------------------------------------


class TestBaseSha:
    """Tests for the _base_sha helper function."""

    def test_valid_sha_returns_stripped(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A 40-hex output with code 0 returns it stripped of its newline."""
        _SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
        assert _SPEC is not None and _SPEC.loader is not None
        tq = importlib.util.module_from_spec(_SPEC)
        _SPEC.loader.exec_module(tq)

        sha = "a" * 40
        fake_result = type("Result", (), {"returncode": 0, "stdout": sha + "\n"})()
        monkeypatch.setattr(tq.subprocess, "run", lambda *a, **kw: fake_result)

        result = tq._base_sha("refs/heads/local/x")
        assert result == sha

    def test_code_128_returns_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Code 128 returns None."""
        _SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
        assert _SPEC is not None and _SPEC.loader is not None
        tq = importlib.util.module_from_spec(_SPEC)
        _SPEC.loader.exec_module(tq)

        fake_result = type("Result", (), {"returncode": 128, "stdout": ""})()
        monkeypatch.setattr(tq.subprocess, "run", lambda *a, **kw: fake_result)

        result = tq._base_sha("refs/heads/local/x")
        assert result is None

    def test_not_a_sha_returns_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        r"""'not-a-sha\n' with code 0 returns None."""
        _SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
        assert _SPEC is not None and _SPEC.loader is not None
        tq = importlib.util.module_from_spec(_SPEC)
        _SPEC.loader.exec_module(tq)

        fake_result = type("Result", (), {"returncode": 0, "stdout": "not-a-sha\n"})()
        monkeypatch.setattr(tq.subprocess, "run", lambda *a, **kw: fake_result)

        result = tq._base_sha("refs/heads/local/x")
        assert result is None

    def test_timeout_expired_returns_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """TimeoutExpired returns None."""
        _SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
        assert _SPEC is not None and _SPEC.loader is not None
        tq = importlib.util.module_from_spec(_SPEC)
        _SPEC.loader.exec_module(tq)

        def raise_timeout(*a: Any, **kw: Any) -> None:
            raise TimeoutExpired("cmd", 60)

        import subprocess as real_subprocess

        monkeypatch.setattr(real_subprocess, "run", raise_timeout)

        result = tq._base_sha("refs/heads/local/x")
        assert result is None

    def test_argv_is_correct(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The argv is exactly as specified."""
        _SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
        assert _SPEC is not None and _SPEC.loader is not None
        tq = importlib.util.module_from_spec(_SPEC)
        _SPEC.loader.exec_module(tq)

        captured_args: list[tuple] = []
        captured_kwargs: list[dict] = []

        def capture_run(*args: Any, **kwargs: Any) -> Any:
            captured_args.append(args)
            captured_kwargs.append(kwargs)
            fake_result = type("Result", (), {"returncode": 0, "stdout": "a" * 40 + "\n"})()
            return fake_result

        monkeypatch.setattr(tq.subprocess, "run", capture_run)

        tq._base_sha("refs/heads/local/x")

        assert len(captured_args) == 1
        expected_argv = [
            "git",
            "-C",
            str(tq.REPO),
            "rev-parse",
            "--verify",
            "refs/heads/local/x^{commit}",
        ]
        assert captured_args[0] == (expected_argv,)

        expected_kwargs = {
            "capture_output": True,
            "text": True,
            "check": False,
            "timeout": 60,
        }
        assert captured_kwargs[0] == expected_kwargs


# ---------------------------------------------------------------------------
# preflight
# ---------------------------------------------------------------------------


class TestPreflight:
    """Tests for preflight using monkeypatches."""

    def test_checkout_uses_sha_not_ref(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Checkout uses sha, not ref."""
        _SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
        assert _SPEC is not None and _SPEC.loader is not None
        tq = importlib.util.module_from_spec(_SPEC)
        _SPEC.loader.exec_module(tq)

        sha = "b" * 40
        monkeypatch.setattr(tq, "_base_sha", lambda base: sha)

        captured_sh_calls: list[tuple] = []

        def fake_sh(cmd: list[str], log: Any = None, **kw: Any) -> int:
            captured_sh_calls.append(tuple(cmd))
            return 0

        monkeypatch.setattr(tq, "sh", fake_sh)

        # Mock attempt_spec and run_contained
        spec_file = tmp_path / "spec.md"
        spec_file.write_text("---\nchecks:\n  - ruff check a/x.py\n---\n")
        monkeypatch.setattr(tq, "attempt_spec", lambda t, q: spec_file)

        def fake_run_contained(
            run: Any, check_dir: Path, *args: Any, **kw: Any
        ) -> tuple[bool, str]:
            return True, "ok"

        monkeypatch.setattr(tq, "run_contained", fake_run_contained)

        # Mock baseline_checks
        monkeypatch.setitem(
            tq.preflight.__globals__,
            "baseline_checks",
            lambda checks, exists: checks,
        )

        task: dict[str, Any] = {"id": "test-task", "class": "TestClass"}
        q = type("Queue", (), {"root": tmp_path})()
        log = tmp_path / "log"

        tq.preflight(task, "refs/heads/local/x", q, log)

        # Find the checkout call
        checkout_calls = [c for c in captured_sh_calls if "checkout" in c]
        assert len(checkout_calls) == 1
        checkout_cmd = checkout_calls[0]
        # The checkout command should end with the sha, not the ref
        assert checkout_cmd[-1] == sha
        assert "refs/heads/local/x" not in checkout_cmd

    def test_none_base_returns_skipped(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """None base returns skipped."""
        _SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
        assert _SPEC is not None and _SPEC.loader is not None
        tq = importlib.util.module_from_spec(_SPEC)
        _SPEC.loader.exec_module(tq)

        monkeypatch.setattr(tq, "_base_sha", lambda base: None)

        captured_sh_calls: list[tuple] = []

        def fake_sh(cmd: list[str], log: Any = None, **kw: Any) -> int:
            captured_sh_calls.append(tuple(cmd))
            return 0

        monkeypatch.setattr(tq, "sh", fake_sh)

        task: dict[str, Any] = {"id": "test-task", "class": "TestClass"}
        q = type("Queue", (), {"root": tmp_path})()
        log = tmp_path / "log"

        passed, note = tq.preflight(task, "refs/heads/local/x", q, log)

        assert passed is True
        assert note == "baseline skipped: base not found"
        # No clone or checkout commands should have been run
        assert len(captured_sh_calls) == 0
