"""Verify child subprocess env, capture_output, and timeout in _run_baseline and _run_one.

Each subprocess invocation must set PYTHONDONTWRITEBYTECODE='1', capture_output=True,
and use the correct timeout.  The parent env and source bytes must remain unchanged.
"""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "mutate.py"

if "mutate_under_test" in sys.modules:
    mut = sys.modules["mutate_under_test"]
else:
    _SPEC = importlib.util.spec_from_file_location("mutate_under_test", _PATH)
    assert _SPEC is not None and _SPEC.loader is not None
    mut = importlib.util.module_from_spec(_SPEC)
    sys.modules[_SPEC.name] = mut
    _SPEC.loader.exec_module(mut)


def _make_repo(tmp_path: Path) -> Path:
    """Create a repo with m.py containing a simple function."""
    repo = tmp_path / "repo"
    src = repo / "src"
    src.mkdir(parents=True)
    (src / "m.py").write_text("def f(a):\n    return a + 1\n")
    return repo


def _write_diff(repo: Path, tmp_path: Path) -> Path:
    """Write a diff that adds both lines as the new file src/m.py."""
    diff_path = tmp_path / "diff.txt"
    diff = (
        "diff --git a/src/m.py b/src/m.py\n"
        "--- /dev/null\n"
        "+++ b/src/m.py\n"
        "@@ -0,0 +1,2 @@\n"
        "+def f(a):\n"
        "+    return a + 1\n"
    )
    diff_path.write_text(diff)
    return diff_path


class TestChildEnvAndFlags:
    """Verify PYTHONDONTWRITEBYTECODE, capture_output, and timeout in child calls."""

    def test_baseline_and_mutants_get_correct_env(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Baseline and each mutant call get env with PYTHONDONTWRITEBYTECODE='1'."""
        # Remove PYTHONDONTWRITEBYTECODE from parent so inherited settings
        # cannot mask the defect.
        monkeypatch.delenv("PYTHONDONTWRITEBYTECODE", raising=False)

        repo = _make_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        original_bytes = (repo / "src" / "m.py").read_bytes()
        original_env = os.environ.copy()

        call_count = 0
        expected_args = ["python", "check.py"]

        def fake_run(cmd, **kwargs):
            nonlocal call_count
            # Verify PYTHONDONTWRITEBYTECODE is set to '1' in child env
            assert kwargs["env"]["PYTHONDONTWRITEBYTECODE"] == "1"
            # Verify capture_output is True
            assert kwargs["capture_output"] is True
            # Verify timeout is 1
            assert kwargs["timeout"] == 1
            # Verify cwd is the repo
            assert kwargs["cwd"] == repo
            # Verify args are the split test command
            assert list(cmd) == expected_args
            call_count += 1
            # First call (baseline) succeeds, subsequent calls (mutants) fail
            if call_count == 1:
                return MagicMock(returncode=0)
            return MagicMock(returncode=1)

        with patch("subprocess.run", side_effect=fake_run):
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    "python check.py",
                    "--timeout",
                    "1",
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )

        # Verify baseline was called and mutants were observed
        assert call_count >= 2, "Expected baseline + at least one mutant call"
        # All mutants killed with timed_out zero
        import json

        report = json.loads((tmp_path / "report.json").read_text())
        assert report["timed_out"] == 0
        assert report["killed"] == report["total"]
        assert report["total"] > 0
        # Parent env unchanged
        assert os.environ == original_env
        # Source bytes unchanged
        assert (repo / "src" / "m.py").read_bytes() == original_bytes

    def test_baseline_timeout_raises_value_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """TimeoutExpired on baseline raises ValueError with exact message."""
        monkeypatch.delenv("PYTHONDONTWRITEBYTECODE", raising=False)

        repo = _make_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)

        def fake_run(cmd, **kwargs):
            # Verify child env has PYTHONDONTWRITEBYTECODE='1'
            assert kwargs["env"]["PYTHONDONTWRITEBYTECODE"] == "1"
            assert kwargs["capture_output"] is True
            assert kwargs["timeout"] == 1
            assert kwargs["cwd"] == repo
            assert list(cmd) == ["python", "check.py"]
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=1)

        with (
            patch("subprocess.run", side_effect=fake_run),
            pytest.raises(ValueError, match=r"^baseline test timed out$"),
        ):
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    "python check.py",
                    "--timeout",
                    "1",
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )

        # No report written and no mutant call
        assert not (tmp_path / "report.json").exists()
