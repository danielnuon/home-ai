"""Tests for the failing baseline: a test command that exits 1 even with unmodified source."""

import importlib.util
import json
import shlex
import sys
from pathlib import Path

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


def _failing_cmd() -> str:
    """A test command that always exits 1 (failing baseline)."""
    return shlex.join(
        [
            sys.executable,
            "-c",
            "import sys; sys.exit(1)",
        ]
    )


def _load_report(tmp_path: Path) -> dict:
    """Load the JSON report."""
    return json.loads((tmp_path / "report.json").read_text())


class TestFailingBaseline:
    """Tests for the failing baseline scenario."""

    def test_failing_test_gives_passed_false(self, tmp_path: Path) -> None:
        """A test command that always exits 1 gives exit 1, passed: false, score: 0.0."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        cmd = [
            "--repo",
            str(repo),
            "--diff",
            str(diff_path),
            "--tests",
            _failing_cmd(),
            "--out",
            str(tmp_path / "report.json"),
        ]
        exit_code = mut.main(cmd)
        assert exit_code == 1
        report = _load_report(tmp_path)
        assert report["passed"] is False
        assert report["score"] == 0.0
        assert report["killed"] == 0
        assert report["total"] > 0

    def test_failing_baseline_cannot_produce_passing_report(self, tmp_path: Path) -> None:
        """Even with --min 0.0, a failing test command cannot yield a passing report."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        cmd = [
            "--repo",
            str(repo),
            "--diff",
            str(diff_path),
            "--tests",
            _failing_cmd(),
            "--min",
            "0.0",
            "--out",
            str(tmp_path / "report.json"),
        ]
        exit_code = mut.main(cmd)
        assert exit_code == 1
        report = _load_report(tmp_path)
        assert report["passed"] is False

    def test_empty_tests_value_cannot_yield_passing_result(self, tmp_path: Path) -> None:
        """An empty --tests value cannot yield a passing result."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        cmd = [
            "--repo",
            str(repo),
            "--diff",
            str(diff_path),
            "--tests",
            "",
            "--out",
            str(tmp_path / "report.json"),
        ]
        exit_code = mut.main(cmd)
        assert exit_code == 1
        report = _load_report(tmp_path)
        assert report["passed"] is False

    def test_nonpositive_timeout_cannot_yield_passing_result(self, tmp_path: Path) -> None:
        """A nonpositive timeout cannot yield a passing result."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        cmd = [
            "--repo",
            str(repo),
            "--diff",
            str(diff_path),
            "--tests",
            _failing_cmd(),
            "--timeout",
            "0",
            "--out",
            str(tmp_path / "report.json"),
        ]
        exit_code = mut.main(cmd)
        assert exit_code == 1
        report = _load_report(tmp_path)
        assert report["passed"] is False

    def test_source_bytes_intact_after_failing_baseline(self, tmp_path: Path) -> None:
        """Source bytes are intact after running with a failing test command."""
        repo = _setup_repo(tmp_path)
        original_source = (repo / "src" / "m.py").read_bytes()
        diff_path = _write_diff(repo, tmp_path)
        cmd = [
            "--repo",
            str(repo),
            "--diff",
            str(diff_path),
            "--tests",
            _failing_cmd(),
            "--out",
            str(tmp_path / "report.json"),
        ]
        mut.main(cmd)
        assert (repo / "src" / "m.py").read_bytes() == original_source

    def test_invalid_baseline_raises_value_error(self, tmp_path: Path) -> None:
        """An invalid baseline (e.g. nonexistent test module) raises ValueError or failure code."""
        repo = _setup_repo(tmp_path)
        diff_path = _write_diff(repo, tmp_path)
        cmd = [
            "--repo",
            str(repo),
            "--diff",
            str(diff_path),
            "--tests",
            shlex.join([sys.executable, "-c", "import nonexistent_module_xyz"]),
            "--out",
            str(tmp_path / "report.json"),
        ]
        exit_code = mut.main(cmd)
        assert exit_code == 1
        report = _load_report(tmp_path)
        assert report["passed"] is False
