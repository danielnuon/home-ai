"""Tests for the main function in scripts/local-coder/mutate.py."""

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
    """Create a minimal repo with src/m.py and a diff file."""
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
    """Killing test command: the mutant should fail."""
    return shlex.join(
        [
            sys.executable,
            "-c",
            "import sys; sys.path.insert(0, 'src'); import m; assert m.f(1) == 2",
        ]
    )


def _passing_cmd() -> str:
    """A command that always passes."""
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


def _load_report(tmp_path: Path) -> dict:
    """Load the JSON report."""
    return json.loads((tmp_path / "report.json").read_text())


class TestMainMutate:
    """Tests for the main function."""

    def test_killing_test_gives_passed_true(self, tmp_path: Path) -> None:
        """A killing test gives exit 0, passed: true, score: 1.0, survived: []."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        exit_code = _run_main(_RunArgs(tmp_path, repo, diff_path, _kill_cmd()))
        assert exit_code == 0
        report = _load_report(tmp_path)
        assert report["passed"] is True
        assert report["score"] == 1.0
        assert report["survived"] == []

    def test_passing_test_gives_passed_false(self, tmp_path: Path) -> None:
        """A command that always passes gives exit 1, score: 0.0, survivors listed."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        exit_code = _run_main(_RunArgs(tmp_path, repo, diff_path, _passing_cmd()))
        assert exit_code == 1
        report = _load_report(tmp_path)
        assert report["score"] == 0.0
        assert len(report["survived"]) > 0
        for s in report["survived"]:
            assert "path" in s
            assert "line" in s
            assert "kind" in s
            assert "before" in s
            assert "after" in s

    def test_min_0_0_with_passing_test_gives_exit_0(self, tmp_path: Path) -> None:
        """--min 0.0 with the always-passing command gives exit 0."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        exit_code = _run_main(_RunArgs(tmp_path, repo, diff_path, _passing_cmd(), min_score=0.0))
        assert exit_code == 0

    def test_diff_only_touches_tests_gives_total_0(self, tmp_path: Path) -> None:
        """A diff that only touches tests/ gives total: 0, score: 1.0, exit 0."""
        repo = _setup_repo(tmp_path)
        tests_dir = repo / "tests"
        tests_dir.mkdir(parents=True)
        (tests_dir / "test_m.py").write_text("def test_f():\n    pass\n")
        diff_path = tmp_path / "diff.txt"
        diff = (
            "diff --git a/tests/test_m.py b/tests/test_m.py\n"
            "--- a/tests/test_m.py\n"
            "+++ b/tests/test_m.py\n"
            "@@ -0,0 +1,2 @@\n"
            "+def test_f():\n"
            "+    pass\n"
        )
        diff_path.write_text(diff)
        exit_code = _run_main(_RunArgs(tmp_path, repo, diff_path, _kill_cmd()))
        assert exit_code == 0
        report = _load_report(tmp_path)
        assert report["total"] == 0
        assert report["score"] == 1.0

    def test_report_is_valid_json_with_exact_keys(self, tmp_path: Path) -> None:
        """The report is valid JSON with exactly the keys in the docstring."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        _run_main(_RunArgs(tmp_path, repo, diff_path, _kill_cmd()))
        report = _load_report(tmp_path)
        expected_keys = {"total", "killed", "timed_out", "score", "min", "passed", "survived"}
        assert set(report.keys()) == expected_keys

    def test_missing_out_exits_with_system_exit_2(self, tmp_path: Path) -> None:
        """Missing --out exits with argparse's SystemExit(2)."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        with pytest.raises(SystemExit) as exc_info:
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    _kill_cmd(),
                ]
            )
        assert exc_info.value.code == 2
