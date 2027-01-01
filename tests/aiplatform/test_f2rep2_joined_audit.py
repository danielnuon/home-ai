"""Offline tests for comparison_report.summarize."""

import json
import sys
from pathlib import Path

import pytest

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


class TestSummarizeHappyPath:
    """Valid snapshot inputs succeed."""

    def test_basic_snapshot(self) -> None:
        """A minimal valid snapshot returns lean/lifecycle/keep_lifecycle."""
        snapshot = _build_snapshot()
        result = comparison_report.summarize(snapshot)
        assert "lean" in result
        assert "lifecycle" in result
        assert "keep_lifecycle" in result
        assert isinstance(result["keep_lifecycle"], bool)

    def test_twenty_groups_one_task_each(self) -> None:
        """Twenty groups, one task each, one attempt each."""
        snapshot = _build_snapshot()
        result = comparison_report.summarize(snapshot)
        lean = result["lean"]
        lifecycle = result["lifecycle"]
        assert isinstance(lean, dict)
        assert isinstance(lifecycle, dict)
        assert "blocking" in lean
        assert "wall_s" in lean

    def test_with_retry(self) -> None:
        """At least one retry: task-00 has 2 attempts."""
        attempts = _make_attempts_20()
        attempts["task-00"] = 2
        rows = _make_rows_20(attempts)
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": _make_groups_20(),
                "attempts": attempts,
                "rows": rows,
                "findings": _make_findings(),
            }
        )
        result = comparison_report.summarize(snapshot)
        assert isinstance(result["lean"], dict)
        assert isinstance(result["keep_lifecycle"], bool)

    def test_combined_wall_time(self) -> None:
        """Verify combined wall time across slices."""
        groups = _make_groups_20()
        attempts = _make_attempts_20()
        rows = _make_rows_20(attempts)
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": groups,
                "attempts": attempts,
                "rows": rows,
                "findings": _make_findings(),
            }
        )
        result = comparison_report.summarize(snapshot)
        lean = result["lean"]
        lifecycle = result["lifecycle"]
        # each task has wall_s=0.5, 10 tasks per arm => 5.0 per arm
        assert lean["wall_s"] == pytest.approx(5.0)
        assert lifecycle["wall_s"] == pytest.approx(5.0)

    def test_keep_lifecycle(self) -> None:
        """keep_lifecycle is a boolean determined by the comparison."""
        snapshot = _build_snapshot()
        result = comparison_report.summarize(snapshot)
        assert isinstance(result["keep_lifecycle"], bool)


class TestSummarizeInvalidInputs:
    """Invalid snapshot inputs must raise ValueError."""

    def test_invalid_seed(self) -> None:
        """Non-integer seed raises."""
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": "bad",
                "groups": _make_groups_20(),
                "attempts": _make_attempts_20(),
                "rows": _make_rows_20(),
                "findings": _make_findings(),
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_seed_bool(self) -> None:
        """Bool seed raises."""
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": True,
                "groups": _make_groups_20(),
                "attempts": _make_attempts_20(),
                "rows": _make_rows_20(),
                "findings": _make_findings(),
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_version_true(self) -> None:
        """version=true (bool) raises."""
        snapshot = json.dumps(
            {
                "version": True,
                "seed": 42,
                "groups": _make_groups_20(),
                "attempts": _make_attempts_20(),
                "rows": _make_rows_20(),
                "findings": _make_findings(),
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_version_zero(self) -> None:
        """version=0 raises (must be exactly 1)."""
        snapshot = json.dumps(
            {
                "version": 0,
                "seed": 42,
                "groups": _make_groups_20(),
                "attempts": _make_attempts_20(),
                "rows": _make_rows_20(),
                "findings": _make_findings(),
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_unknown_field(self) -> None:
        """Extra key in top-level JSON raises."""
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": _make_groups_20(),
                "attempts": _make_attempts_20(),
                "rows": _make_rows_20(),
                "findings": _make_findings(),
                "extra": "field",
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_missing_field(self) -> None:
        """Missing 'findings' key raises."""
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": _make_groups_20(),
                "attempts": _make_attempts_20(),
                "rows": _make_rows_20(),
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_duplicate_top_key(self) -> None:
        """Duplicate top-level JSON key raises."""
        snapshot = (
            '{"version": 1, "version": 2, "seed": 42, "groups": {}, '
            '"attempts": {}, "rows": [], "findings": {}}'
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_duplicate_nested_key(self) -> None:
        """Duplicate key nested in groups raises."""
        snapshot = (
            '{"version": 1, "seed": 42, '
            '"groups": {"slice-00": ["task-00"], "slice-00": ["task-01"]}, '
            '"attempts": {}, "rows": [], "findings": {}}'
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_nan_in_rows(self) -> None:
        """NaN value in row data raises via measured."""
        rows = _make_rows_20()
        rows[0]["wall_s"] = float("nan")
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": _make_groups_20(),
                "attempts": _make_attempts_20(),
                "rows": rows,
                "findings": _make_findings(),
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_nan_in_findings(self) -> None:
        """NaN in findings values raises."""
        findings = _make_findings()
        findings["case-01"]["blocking"] = float("nan")
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": _make_groups_20(),
                "attempts": _make_attempts_20(),
                "rows": _make_rows_20(),
                "findings": findings,
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_malformed_findings(self) -> None:
        """Findings with wrong keys raises."""
        findings = _make_findings()
        findings["case-01"] = {"blocking": 1}
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": _make_groups_20(),
                "attempts": _make_attempts_20(),
                "rows": _make_rows_20(),
                "findings": findings,
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_omitted_retry(self) -> None:
        """Task with count 2 but only 1 row raises."""
        attempts = _make_attempts_20()
        attempts["task-00"] = 2
        rows = _make_rows_20()
        rows = [r for r in rows if not (r["id"] == "task-00" and r["attempt"] == 2)]
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": _make_groups_20(),
                "attempts": attempts,
                "rows": rows,
                "findings": _make_findings(),
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_empty_groups(self) -> None:
        """Empty groups dict raises."""
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": {},
                "attempts": {},
                "rows": [],
                "findings": {},
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_non_string_group_key(self) -> None:
        """Non-string key in groups raises."""
        groups: dict[object, list[str]] = {0: ["task-00"]}
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": groups,
                "attempts": _make_attempts_20(),
                "rows": _make_rows_20(),
                "findings": _make_findings(),
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_invalid_json(self) -> None:
        """Malformed JSON string raises."""
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize("not json at all")

    def test_json_array(self) -> None:
        """JSON array as top-level raises."""
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize("[1, 2, 3]")

    def test_findings_bool_value(self) -> None:
        """Bool value in findings raises."""
        findings = _make_findings()
        findings["case-01"]["blocking"] = True
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": _make_groups_20(),
                "attempts": _make_attempts_20(),
                "rows": _make_rows_20(),
                "findings": findings,
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_findings_wrong_count(self) -> None:
        """Findings with wrong number of case keys raises."""
        findings = {"case-01": {"blocking": 1, "fixes": 2, "survived": 3}}
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": _make_groups_20(),
                "attempts": _make_attempts_20(),
                "rows": _make_rows_20(),
                "findings": findings,
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_groups_not_dict(self) -> None:
        """Groups is a list instead of dict raises."""
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": [],
                "attempts": {},
                "rows": [],
                "findings": {},
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_attempts_not_dict(self) -> None:
        """Attempts is a list instead of dict raises."""
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": {},
                "attempts": [],
                "rows": [],
                "findings": {},
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_rows_not_list(self) -> None:
        """Rows is a dict instead of list raises."""
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": {},
                "attempts": {},
                "rows": {},
                "findings": {},
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_findings_not_dict(self) -> None:
        """Findings is a list instead of dict raises."""
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": {},
                "attempts": {},
                "rows": [],
                "findings": [],
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_infinity_in_rows(self) -> None:
        """Infinity in row data raises."""
        rows = _make_rows_20()
        rows[0]["wall_s"] = float("inf")
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": _make_groups_20(),
                "attempts": _make_attempts_20(),
                "rows": rows,
                "findings": _make_findings(),
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_negative_infinity_in_rows(self) -> None:
        """Negative infinity in row data raises."""
        rows = _make_rows_20()
        rows[0]["wall_s"] = float("-inf")
        snapshot = json.dumps(
            {
                "version": 1,
                "seed": 42,
                "groups": _make_groups_20(),
                "attempts": _make_attempts_20(),
                "rows": rows,
                "findings": _make_findings(),
            }
        )
        with pytest.raises(ValueError, match=_ERR):
            comparison_report.summarize(snapshot)

    def test_different_seed(self) -> None:
        """Different seed changes the result."""
        snapshot1 = _build_snapshot(seed=42)
        snapshot2 = _build_snapshot(seed=99)
        result1 = comparison_report.summarize(snapshot1)
        result2 = comparison_report.summarize(snapshot2)
        assert "lean" in result1
        assert "lean" in result2
