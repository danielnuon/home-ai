"""Tests for baseline_checks, preflight, and _needs_preflight helpers."""

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

_DIR = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
_SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)

# Insert a fake run module so run_contained can be called without docker
_fake_run = type(
    "run",
    (),
    {
        "IMAGE": "fake-image",
        "TASKS": Path("/nonexistent/work"),
        "run_args": lambda *a: [],
        "proxy_problems": lambda *a: [],
    },
)
sys.modules["run"] = _fake_run

_SPEC.loader.exec_module(tq)


@pytest.fixture(autouse=True)
def _patch_base_sha(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tq, "_base_sha", lambda base: "a" * 40)


# ---------------------------------------------------------------------------
# baseline_checks
# ---------------------------------------------------------------------------


class TestBaselineChecks:
    """Direct unit tests for baseline_checks."""

    def test_keeps_ruff_check_when_file_exists(self) -> None:
        """Ruff check a/x.py is kept when a/x.py exists."""
        checks = ["ruff check a/x.py"]
        result = tq.baseline_checks(checks, lambda p: p == "a/x.py")
        assert result == ["ruff check a/x.py"]

    def test_keeps_mypy_when_file_exists(self) -> None:
        """Mypy --follow-imports=silent a/x.py is kept when a/x.py exists."""
        checks = ["mypy --follow-imports=silent a/x.py"]
        result = tq.baseline_checks(checks, lambda p: p == "a/x.py")
        assert result == ["mypy --follow-imports=silent a/x.py"]

    def test_drops_pytest_check(self) -> None:
        """Python -m pytest is not a baseline tool, so it is dropped."""
        checks = ["python -m pytest -q tests/t.py"]
        result = tq.baseline_checks(checks, lambda p: True)
        assert result == []

    def test_drops_ruff_check_when_file_missing(self) -> None:
        """Ruff check new/y.py is dropped when new/y.py does not exist."""
        checks = ["ruff check new/y.py"]
        result = tq.baseline_checks(checks, lambda p: p != "new/y.py")
        assert result == []

    def test_keeps_python_m_mypy_when_file_exists(self) -> None:
        """Python -m mypy a/x.py is kept when a/x.py exists."""
        checks = ["python -m mypy a/x.py"]
        result = tq.baseline_checks(checks, lambda p: p == "a/x.py")
        assert result == ["python -m mypy a/x.py"]

    def test_drops_check_with_unclosed_quote(self) -> None:
        """A check that shlex cannot split is dropped."""
        checks = ['ruff check "broken']
        result = tq.baseline_checks(checks, lambda p: True)
        assert result == []

    def test_keeps_order(self) -> None:
        """The order of baseline checks is preserved."""
        checks = [
            "ruff check a/x.py",
            "python -m pytest -q tests/t.py",
            "mypy --follow-imports=silent a/x.py",
        ]
        result = tq.baseline_checks(checks, lambda p: p == "a/x.py")
        assert result == [
            "ruff check a/x.py",
            "mypy --follow-imports=silent a/x.py",
        ]

    def test_keeps_pydoclint(self) -> None:
        """Pydoclint a/x.py is kept when a/x.py exists."""
        checks = ["pydoclint a/x.py"]
        result = tq.baseline_checks(checks, lambda p: p == "a/x.py")
        assert result == ["pydoclint a/x.py"]

    def test_drops_pydoclint_when_file_missing(self) -> None:
        """Pydoclint new/y.py is dropped when new/y.py does not exist."""
        checks = ["pydoclint new/y.py"]
        result = tq.baseline_checks(checks, lambda p: p != "new/y.py")
        assert result == []


# ---------------------------------------------------------------------------
# preflight
# ---------------------------------------------------------------------------


class TestPreflight:
    """Tests for preflight using monkeypatches."""

    def _make_task(self, **kw: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "id": "task-1",
            "class": "test",
            "attempts": 1,
            "baseline_ok": False,
        }
        base.update(kw)
        return base

    def _make_queue(self, tmp_path: Path) -> Any:
        q = tq.Queue(tmp_path / "q")
        return q

    def _make_spec_file(self, tmp_path: Path, checks: list[str]) -> Path:
        spec_file = tmp_path / "spec.md"
        lines = ["---"]
        if checks:
            lines.append("checks:")
            for c in checks:
                lines.append(f"  - {c}")
        lines.append("---")
        spec_file.write_text("\n".join(lines) + "\n")
        return spec_file

    def _patch_sh(self, tq: Any) -> None:
        def fake_sh(cmd, log=None, timeout=600, cwd=None):
            return 0

        tq.sh = fake_sh  # type: ignore[assignment]

    def _unpatch_sh(self, tq: Any, orig: Any) -> None:
        tq.sh = orig  # type: ignore[assignment]

    def test_first_failing_check_returns_false(self, tmp_path: Path) -> None:
        """The first failing baseline check returns False with its name."""
        task = self._make_task()
        q = self._make_queue(tmp_path)
        log = tmp_path / "log"
        log.touch()

        orig_sh = tq.sh
        self._patch_sh(tq)

        def fake_run_contained(run, check_dir, cls, check, log):
            if check == "ruff check a/x.py":
                return False, "exit 1"
            return True, "ok"

        orig_rc = tq.run_contained
        tq.run_contained = fake_run_contained  # type: ignore[assignment]

        spec_file = self._make_spec_file(tmp_path, ["ruff check a/x.py", "mypy a/x.py"])
        orig_as = tq.attempt_spec
        tq.attempt_spec = lambda t, q: spec_file  # type: ignore[assignment]

        orig_bc = tq.baseline_checks
        tq.baseline_checks = lambda checks, exists: checks  # type: ignore[assignment]

        try:
            passed, note = tq.preflight(task, "main", q, log)
            assert passed is False
            assert "ruff check a/x.py" in note
        finally:
            self._unpatch_sh(tq, orig_sh)
            tq.run_contained = orig_rc  # type: ignore[assignment]
            tq.attempt_spec = orig_as  # type: ignore[assignment]
            tq.baseline_checks = orig_bc  # type: ignore[assignment]

    def test_all_passing_returns_true(self, tmp_path: Path) -> None:
        """All passing baseline checks return True with a count."""
        task = self._make_task()
        q = self._make_queue(tmp_path)
        log = tmp_path / "log"
        log.touch()

        orig_sh = tq.sh
        self._patch_sh(tq)

        def fake_run_contained(run, check_dir, cls, check, log):
            return True, "ok"

        orig_rc = tq.run_contained
        tq.run_contained = fake_run_contained  # type: ignore[assignment]

        spec_file = self._make_spec_file(tmp_path, ["ruff check a/x.py"])
        orig_as = tq.attempt_spec
        tq.attempt_spec = lambda t, q: spec_file  # type: ignore[assignment]

        orig_bc = tq.baseline_checks
        tq.baseline_checks = lambda checks, exists: checks  # type: ignore[assignment]

        try:
            passed, note = tq.preflight(task, "main", q, log)
            assert passed is True
            assert "1 baseline checks passed" in note
        finally:
            self._unpatch_sh(tq, orig_sh)
            tq.run_contained = orig_rc  # type: ignore[assignment]
            tq.attempt_spec = orig_as  # type: ignore[assignment]
            tq.baseline_checks = orig_bc  # type: ignore[assignment]

    def test_no_baseline_checks_returns_true(self, tmp_path: Path) -> None:
        """No baseline checks (all filtered out) returns True with 0 count."""
        task = self._make_task()
        q = self._make_queue(tmp_path)
        log = tmp_path / "log"
        log.touch()

        orig_sh = tq.sh
        self._patch_sh(tq)

        # pytest is not a baseline tool, so it should be filtered out
        spec_file = self._make_spec_file(tmp_path, ["python -m pytest -q tests/t.py"])
        orig_as = tq.attempt_spec
        tq.attempt_spec = lambda t, q: spec_file  # type: ignore[assignment]

        try:
            passed, note = tq.preflight(task, "main", q, log)
            assert passed is True
            assert "0 baseline checks passed" in note
        finally:
            self._unpatch_sh(tq, orig_sh)
            tq.attempt_spec = orig_as  # type: ignore[assignment]

    def test_preflight_folder_removed(self, tmp_path: Path) -> None:
        """The preflight folder is removed after preflight completes."""
        task = self._make_task()
        q = self._make_queue(tmp_path)
        log = tmp_path / "log"
        log.touch()

        orig_sh = tq.sh
        self._patch_sh(tq)

        def fake_run_contained(run, check_dir, cls, check, log):
            return True, "ok"

        orig_rc = tq.run_contained
        tq.run_contained = fake_run_contained  # type: ignore[assignment]

        spec_file = self._make_spec_file(tmp_path, ["ruff check a/x.py"])
        orig_as = tq.attempt_spec
        tq.attempt_spec = lambda t, q: spec_file  # type: ignore[assignment]

        orig_bc = tq.baseline_checks
        tq.baseline_checks = lambda checks, exists: checks  # type: ignore[assignment]

        try:
            passed, _note = tq.preflight(task, "main", q, log)
            assert passed is True
            # Nothing is made in the queue's own folder (test_pf2 covers the real one)
            assert not (q.root / "preflight").exists()
        finally:
            self._unpatch_sh(tq, orig_sh)
            tq.run_contained = orig_rc  # type: ignore[assignment]
            tq.attempt_spec = orig_as  # type: ignore[assignment]
            tq.baseline_checks = orig_bc  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# _needs_preflight
# ---------------------------------------------------------------------------


class TestNeedsPreflight:
    """Tests for _needs_preflight helper."""

    def test_attempt_1_no_baseline_ok(self) -> None:
        """Attempt 1 without baseline_ok returns True."""
        task: dict[str, Any] = {"attempts": 1}
        assert tq._needs_preflight(task) is True

    def test_attempt_2_no_baseline_ok(self) -> None:
        """Attempt 2 without baseline_ok returns False."""
        task: dict[str, Any] = {"attempts": 2}
        assert tq._needs_preflight(task) is False

    def test_attempt_1_with_baseline_ok(self) -> None:
        """Attempt 1 with baseline_ok returns False."""
        task: dict[str, Any] = {"attempts": 1, "baseline_ok": True}
        assert tq._needs_preflight(task) is False

    def test_attempt_0_no_baseline_ok(self) -> None:
        """Attempt 0 without baseline_ok returns False."""
        task: dict[str, Any] = {"attempts": 0}
        assert tq._needs_preflight(task) is False
