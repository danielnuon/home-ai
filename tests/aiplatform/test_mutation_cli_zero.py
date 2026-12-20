"""Tests for CLI zero-mutation report and missing-option validation."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "mutate.py"
_SPEC = __import__("importlib.util").util.spec_from_file_location("mutate_zero", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mut = __import__("importlib.util").util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mut
_SPEC.loader.exec_module(mut)


def _empty_diff_path(tmp_path: Path) -> Path:
    """Write an empty diff file (no changed lines) under tmp_path."""
    diff_path = tmp_path / "empty.diff"
    diff_path.write_text("")
    return diff_path


def _repo_path(tmp_path: Path) -> Path:
    """Create a minimal repo directory under tmp_path."""
    repo = tmp_path / "repo"
    repo.mkdir()
    return repo


def _tests_cmd() -> str:
    """A simple test command that always passes."""
    return f"{sys.executable} -c 'print(\"ok\")'"


class TestMissingOptions:
    """Argparse must reject missing required options with SystemExit(2)."""

    @pytest.mark.parametrize(
        "flag,value",
        [
            ("--repo", None),
            ("--diff", None),
            ("--tests", None),
            ("--out", None),
        ],
    )
    def test_missing_required_option_exits_2(self, tmp_path: Path, flag: str, value: None) -> None:
        """Removing each required option independently raises SystemExit(2)."""
        repo = _repo_path(tmp_path)
        diff_path = _empty_diff_path(tmp_path)
        cmd = [
            "--repo",
            str(repo),
            "--diff",
            str(diff_path),
            "--tests",
            _tests_cmd(),
            "--out",
            str(tmp_path / "report.json"),
        ]
        # Remove the flag and its value
        if flag == "--repo":
            cmd = cmd[2:]
        elif flag == "--diff":
            cmd = cmd[4:]
        elif flag == "--tests":
            cmd = cmd[6:]
        elif flag == "--out":
            cmd = cmd[8:]

        stderr = ""
        with patch("sys.stderr", new_callable=lambda: _StderrCapture()) as mock_stderr:
            with pytest.raises(SystemExit) as exc_info:
                mut.main(cmd)
            stderr = mock_stderr.getvalue()
        assert exc_info.value.code == 2
        assert flag in stderr

    @pytest.mark.parametrize(
        "flag,value",
        [
            ("--repo", None),
            ("--diff", None),
            ("--tests", None),
            ("--out", None),
        ],
    )
    def test_missing_required_option_stderr_contains_flag(
        self, tmp_path: Path, flag: str, value: None
    ) -> None:
        """The missing flag name appears in stderr."""
        repo = _repo_path(tmp_path)
        diff_path = _empty_diff_path(tmp_path)
        cmd = [
            "--repo",
            str(repo),
            "--diff",
            str(diff_path),
            "--tests",
            _tests_cmd(),
            "--out",
            str(tmp_path / "report.json"),
        ]
        if flag == "--repo":
            cmd = cmd[2:]
        elif flag == "--diff":
            cmd = cmd[4:]
        elif flag == "--tests":
            cmd = cmd[6:]
        elif flag == "--out":
            cmd = cmd[8:]

        stderr = ""
        with patch("sys.stderr", new_callable=lambda: _StderrCapture()) as mock_stderr:
            with pytest.raises(SystemExit) as exc_info:
                mut.main(cmd)
            stderr = mock_stderr.getvalue()
        assert exc_info.value.code == 2
        assert flag in stderr


class _StderrCapture:
    """Capture stderr writes for assertion."""

    def __init__(self) -> None:
        self._value = ""

    def write(self, msg: str) -> None:
        self._value += msg

    def flush(self) -> None:
        pass

    def getvalue(self) -> str:
        return self._value


class TestZeroMutationReport:
    """With every option present and an empty diff, main returns 0 with a zero report."""

    def test_zero_mutations_returns_0(self, tmp_path: Path) -> None:
        """Empty diff with all options present returns exit code 0."""
        repo = _repo_path(tmp_path)
        diff_path = _empty_diff_path(tmp_path)
        with patch("subprocess.run") as mock_run:
            exit_code = mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    _tests_cmd(),
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )
        assert exit_code == 0
        mock_run.assert_not_called()

    def test_zero_mutations_report_all_counts_zero(self, tmp_path: Path) -> None:
        """The JSON report has total=0, killed=0, timed_out=0."""
        repo = _repo_path(tmp_path)
        diff_path = _empty_diff_path(tmp_path)
        with patch("subprocess.run") as mock_run:
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    _tests_cmd(),
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )
        mock_run.assert_not_called()
        report = json.loads((tmp_path / "report.json").read_text())
        assert report["total"] == 0
        assert report["killed"] == 0
        assert report["timed_out"] == 0

    def test_zero_mutations_score_is_1_0(self, tmp_path: Path) -> None:
        """Score is 1.0 when total is 0."""
        repo = _repo_path(tmp_path)
        diff_path = _empty_diff_path(tmp_path)
        with patch("subprocess.run") as mock_run:
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    _tests_cmd(),
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )
        mock_run.assert_not_called()
        report = json.loads((tmp_path / "report.json").read_text())
        assert report["score"] == 1.0

    def test_zero_mutations_passed_is_true(self, tmp_path: Path) -> None:
        """Passed is true when score >= min."""
        repo = _repo_path(tmp_path)
        diff_path = _empty_diff_path(tmp_path)
        with patch("subprocess.run") as mock_run:
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    _tests_cmd(),
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )
        mock_run.assert_not_called()
        report = json.loads((tmp_path / "report.json").read_text())
        assert report["passed"] is True

    def test_zero_mutations_no_survivors(self, tmp_path: Path) -> None:
        """Survived is an empty list."""
        repo = _repo_path(tmp_path)
        diff_path = _empty_diff_path(tmp_path)
        with patch("subprocess.run") as mock_run:
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    _tests_cmd(),
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )
        mock_run.assert_not_called()
        report = json.loads((tmp_path / "report.json").read_text())
        assert report["survived"] == []

    def test_zero_mutations_report_matches_json_dumps_indent_2(self, tmp_path: Path) -> None:
        """The file content matches json.dumps(parsed, indent=2) exactly."""
        repo = _repo_path(tmp_path)
        diff_path = _empty_diff_path(tmp_path)
        with patch("subprocess.run") as mock_run:
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    _tests_cmd(),
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )
        mock_run.assert_not_called()
        raw = (tmp_path / "report.json").read_text()
        report = json.loads(raw)
        assert raw == json.dumps(report, indent=2)

    def test_zero_mutations_with_custom_min(self, tmp_path: Path) -> None:
        """With --min 0.5, score 1.0 >= 0.5 gives passed true."""
        repo = _repo_path(tmp_path)
        diff_path = _empty_diff_path(tmp_path)
        with patch("subprocess.run") as mock_run:
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    _tests_cmd(),
                    "--min",
                    "0.5",
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )
        mock_run.assert_not_called()
        report = json.loads((tmp_path / "report.json").read_text())
        assert report["min"] == 0.5
        assert report["passed"] is True
        assert report["score"] == 1.0

    def test_zero_mutations_subprocess_never_called(self, tmp_path: Path) -> None:
        """subprocess.run must not be called for zero mutants."""
        repo = _repo_path(tmp_path)
        diff_path = _empty_diff_path(tmp_path)
        with patch("subprocess.run") as mock_run:
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    _tests_cmd(),
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )
        mock_run.assert_not_called()

    def test_zero_mutations_report_has_all_keys(self, tmp_path: Path) -> None:
        """The report dict has exactly the expected keys."""
        repo = _repo_path(tmp_path)
        diff_path = _empty_diff_path(tmp_path)
        with patch("subprocess.run") as mock_run:
            mut.main(
                [
                    "--repo",
                    str(repo),
                    "--diff",
                    str(diff_path),
                    "--tests",
                    _tests_cmd(),
                    "--out",
                    str(tmp_path / "report.json"),
                ]
            )
        mock_run.assert_not_called()
        report = json.loads((tmp_path / "report.json").read_text())
        expected_keys = {"total", "killed", "timed_out", "score", "min", "passed", "survived"}
        assert set(report.keys()) == expected_keys
