"""Regression tests for mutation precheck: invalid args, failed baseline, green baseline."""

import importlib.util
import json
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "mutate.py"
_SPEC = importlib.util.spec_from_file_location("mutate_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mut = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mut
_SPEC.loader.exec_module(mut)


def _setup_repo(tmp_path: Path) -> Path:
    """Create a minimal repo with src/m.py."""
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


def _kill_cmd() -> str:
    """A test command that always fails."""
    return shlex.join(
        [
            sys.executable,
            "-c",
            "import sys; sys.exit(1)",
        ]
    )


def _passing_cmd() -> str:
    """A test command that always passes."""
    return shlex.join([sys.executable, "-c", "print('ok')"])


@dataclass(frozen=True)
class _RunArgs:
    """Arguments for _run_main."""

    tmp_path: Path
    repo: Path
    diff_path: Path
    tests_cmd: str
    min_score: float | None = None
    timeout: int | None = None


def _run_main(args: _RunArgs) -> int:
    """Run main with the given parameters and return the exit code."""
    tmp_path = args.tmp_path
    repo = args.repo
    diff_path = args.diff_path
    tests_cmd = args.tests_cmd
    cmd = [
        "--repo",
        str(repo),
        "--diff",
        str(diff_path),
        "--tests",
        tests_cmd,
        "--out",
        str(tmp_path / "report.json"),
    ]
    if args.min_score is not None:
        cmd.extend(["--min", str(args.min_score)])
    if args.timeout is not None:
        cmd.extend(["--timeout", str(args.timeout)])
    return mut.main(cmd)


class TestInvalidArgs:
    """Tests for invalid argument validation."""

    def test_empty_test_cmd_raises_value_error(self, tmp_path: Path) -> None:
        """An empty test command string raises ValueError."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        with pytest.raises(ValueError, match="test command must not be empty"):
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    "",
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )

    def test_zero_timeout_raises_value_error(self, tmp_path: Path) -> None:
        """A timeout of 0 raises ValueError."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        with pytest.raises(ValueError, match="timeout must be positive"):
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    _passing_cmd(),
                    "--timeout",
                    "0",
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )

    def test_negative_timeout_raises_value_error(self, tmp_path: Path) -> None:
        """A negative timeout raises ValueError."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        with pytest.raises(ValueError, match="timeout must be positive"):
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    _passing_cmd(),
                    "--timeout",
                    "-1",
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )

    def test_min_above_1_raises_value_error(self, tmp_path: Path) -> None:
        """A min score above 1 raises ValueError."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        with pytest.raises(ValueError, match="min must be between 0 and 1 inclusive"):
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    _passing_cmd(),
                    "--min",
                    "1.1",
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )

    def test_min_below_0_raises_value_error(self, tmp_path: Path) -> None:
        """A min score below 0 raises ValueError."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        with pytest.raises(ValueError, match="min must be between 0 and 1 inclusive"):
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    _passing_cmd(),
                    "--min",
                    "-0.1",
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )

    def test_nan_min_raises_value_error(self, tmp_path: Path) -> None:
        """A NaN min score raises ValueError."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        with pytest.raises(ValueError, match="min must be between 0 and 1 inclusive"):
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    _passing_cmd(),
                    "--min",
                    "nan",
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )


class TestFailedBaseline:
    """Tests for failed baseline detection."""

    def test_failed_baseline_raises_value_error(self, tmp_path: Path) -> None:
        """A failing baseline test raises ValueError before producing a report."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        with pytest.raises(ValueError, match="baseline test failed"):
            _run_main(_RunArgs(tmp_path, repo, diff_path, _kill_cmd()))
        assert not (tmp_path / "report.json").exists()


class TestGreenBaseline:
    """Tests for green baseline (passing original test)."""

    def test_green_baseline_runs_mutants(self, tmp_path: Path) -> None:
        """A passing baseline allows mutants to run and produces a report."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        exit_code = _run_main(_RunArgs(tmp_path, repo, diff_path, _passing_cmd()))
        assert exit_code == 1
        report = json.loads((tmp_path / "report.json").read_text())
        assert report["total"] > 0
        assert report["score"] == 0.0
        assert len(report["survived"]) > 0
