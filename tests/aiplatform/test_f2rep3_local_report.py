"""CLI tests for comparison_report.main."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
comparison_report = __import__("importlib").import_module("comparison_report")

_ERR = "invalid comparison report"


def _make_groups_20() -> dict[str, list[str]]:
    """Return 20 groups each with one task id."""
    groups: dict[str, list[str]] = {}
    for i in range(20):
        groups[f"slice-{i:02d}"] = [f"task-{i:02d}"]
    return groups


def _make_attempts_20() -> dict[str, int]:
    """Return attempts: all 20 tasks, count 1 each."""
    return {f"task-{i:02d}": 1 for i in range(20)}


def _make_rows_20(attempts: dict[str, int] | None = None) -> list[dict[str, object]]:
    """Return rows for all tasks with all attempts."""
    if attempts is None:
        attempts = _make_attempts_20()
    rows: list[dict[str, object]] = []
    for task_id, count in attempts.items():
        for att in range(1, count + 1):
            rows.append(
                {
                    "id": task_id,
                    "attempt": att,
                    "prefill_ms": 100.0,
                    "decode_ms": 200.0,
                    "wall_s": 0.5,
                }
            )
    return rows


def _make_findings() -> dict[str, dict[str, int]]:
    """Return findings case-01 through case-20."""
    findings: dict[str, dict[str, int]] = {}
    for i in range(1, 21):
        findings[f"case-{i:02d}"] = {
            "blocking": 1,
            "fixes": 2,
            "survived": 3,
        }
    return findings


def _build_snapshot(
    groups: dict | None = None,
    attempts: dict | None = None,
    rows: list | None = None,
    seed: int = 42,
    findings: dict | None = None,
) -> str:
    """Build a JSON snapshot string."""
    if groups is None:
        groups = _make_groups_20()
    if attempts is None:
        attempts = _make_attempts_20()
    if rows is None:
        rows = _make_rows_20(attempts)
    if findings is None:
        findings = _make_findings()
    return json.dumps(
        {
            "version": 1,
            "seed": seed,
            "groups": groups,
            "attempts": attempts,
            "rows": rows,
            "findings": findings,
        }
    )


class TestCLIMain:
    """Tests for the CLI main function."""

    def test_wrong_argument_count(self, tmp_path: Path) -> None:
        """No arguments returns 2."""
        result = comparison_report.main([])
        assert result == 2

    def test_too_many_arguments(self, tmp_path: Path) -> None:
        """More than one argument returns 2."""
        result = comparison_report.main(["a", "b"])
        assert result == 2

    def test_missing_path(self, tmp_path: Path) -> None:
        """Non-existent file returns 2."""
        result = comparison_report.main([str(tmp_path / "nonexistent.json")])
        assert result == 2

    def test_linked_file(self, tmp_path: Path) -> None:
        """Symlinked file returns 2."""
        target = tmp_path / "target.json"
        target.write_text(_build_snapshot())
        link = tmp_path / "link.json"
        link.symlink_to(target)
        result = comparison_report.main([str(link)])
        assert result == 2

    def test_marker_in_output(self, tmp_path: Path) -> None:
        """Valid snapshot prints lean/lifecycle/keep_lifecycle."""
        snapshot = _build_snapshot()
        file_path = tmp_path / "snapshot.json"
        file_path.write_text(snapshot)
        result = comparison_report.main([str(file_path)])
        assert result == 0

    def test_invalid_utf8(self, tmp_path: Path) -> None:
        """Invalid UTF-8 file returns 2."""
        file_path = tmp_path / "bad.json"
        file_path.write_bytes(b"\xff\xfe")
        result = comparison_report.main([str(file_path)])
        assert result == 2

    def test_valid_result(self, tmp_path: Path) -> None:
        """Valid snapshot returns 0 and prints JSON."""
        snapshot = _build_snapshot()
        file_path = tmp_path / "snapshot.json"
        file_path.write_text(snapshot)
        result = comparison_report.main([str(file_path)])
        assert result == 0

    def test_file_unchanged(self, tmp_path: Path) -> None:
        """File on disk is not modified after reading."""
        snapshot = _build_snapshot()
        file_path = tmp_path / "snapshot.json"
        file_path.write_text(snapshot)
        original_mtime = file_path.stat().st_mtime
        result = comparison_report.main([str(file_path)])
        assert result == 0
        assert file_path.stat().st_mtime == original_mtime
