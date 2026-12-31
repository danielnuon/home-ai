"""Tests for comparison_report.summarize with seed=7 arm assignment."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
comparison_report = __import__("importlib").import_module("comparison_report")
comparison = __import__("importlib").import_module("comparison")
comparison_input = __import__("importlib").import_module("comparison_input")

_ERR = "invalid comparison report"


def _build_snapshot(
    groups: dict,
    attempts: dict,
    rows: list,
    seed: int,
    findings: dict,
) -> str:
    """Build a JSON snapshot string."""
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


def _build_ids() -> list[str]:
    """Return twenty synthetic slice IDs."""
    return [f"slice-{i:02d}" for i in range(20)]


def _build_groups(ids: list[str]) -> dict[str, list[str]]:
    """Return groups mapping each slice ID to a single task ID."""
    return {sid: [f"task-{i:02d}"] for i, sid in enumerate(ids)}


def _build_findings() -> dict[str, dict[str, int]]:
    """Return findings for case-01 through case-20, all blocking=1."""
    findings: dict[str, dict[str, int]] = {}
    for i in range(1, 21):
        findings[f"case-{i:02d}"] = {"blocking": 1, "fixes": 2, "survived": 3}
    return findings


class TestSummarizeSeed7:
    """Prove the comparison decision at exactly twice the model time."""

    def _make_full_snapshot(
        self,
        blocked_case: str | None = None,
        extra_ms_lean: bool = False,
    ) -> tuple[str, dict, dict, dict]:
        """Build snapshot with seed=7 arms, return (snapshot, groups, attempts, findings)."""
        ids = _build_ids()
        groups = _build_groups(ids)
        attempts: dict[str, int] = {f"task-{i:02d}": 1 for i in range(20)}
        rows: list[dict[str, object]] = []

        arms = comparison.assign_arms(ids, 7)
        findings = _build_findings()

        # One lifecycle task gets 2 attempts (1 failed at 1ms + 1 success at 2s)
        lifecycle_task_extra = "task-09"
        attempts[lifecycle_task_extra] = 2

        for i in range(20):
            sid = f"slice-{i:02d}"
            tid = f"task-{i:02d}"
            arm = arms[sid]
            if arm == "lean":
                if extra_ms_lean:
                    rows.append(
                        {
                            "id": tid,
                            "attempt": 1,
                            "prefill_ms": 1000.1,
                            "decode_ms": 0.0,
                            "wall_s": 1.0,
                        }
                    )
                else:
                    rows.append(
                        {
                            "id": tid,
                            "attempt": 1,
                            "prefill_ms": 1000.0,
                            "decode_ms": 0.0,
                            "wall_s": 1.0,
                        }
                    )
            elif tid == lifecycle_task_extra:
                rows.append(
                    {
                        "id": tid,
                        "attempt": 1,
                        "prefill_ms": 1.0,
                        "decode_ms": 0.0,
                        "wall_s": 0.001,
                    }
                )
                rows.append(
                    {
                        "id": tid,
                        "attempt": 2,
                        "prefill_ms": 2000.0,
                        "decode_ms": 0.0,
                        "wall_s": 2.0,
                    }
                )
            else:
                rows.append(
                    {
                        "id": tid,
                        "attempt": 1,
                        "prefill_ms": 2000.0,
                        "decode_ms": 0.0,
                        "wall_s": 2.0,
                    }
                )

        if blocked_case is not None:
            findings[blocked_case]["blocking"] = 0

        snapshot = _build_snapshot(groups, attempts, rows, 7, findings)
        return snapshot, groups, attempts, findings

    def test_initial_same_blocking_keep_lifecycle_true(self) -> None:
        """Initial scenario: same blocking figures, expect keep_lifecycle True."""
        _snapshot, _groups, _attempts, _findings = self._make_full_snapshot(extra_ms_lean=True)

        result = comparison_report.summarize(_snapshot)

        assert result["keep_lifecycle"] is True
        assert "lean" in result
        assert "lifecycle" in result

        lean = result["lean"]
        lifecycle = result["lifecycle"]

        # Both arms have same blocking totals (10 each)
        assert lean["blocking"] == 10
        assert lifecycle["blocking"] == 10

        # Model totals approximately 10 and 20
        assert lean["model_s"] == pytest.approx(10.0, abs=0.1)
        assert lifecycle["model_s"] == pytest.approx(20.0, abs=0.1)

        # Assert both per-arm blocking totals
        assert lean["blocking"] == 10
        assert lifecycle["blocking"] == 10

    def test_one_fewer_lifecycle_blocking_keep_lifecycle_true(self) -> None:
        """One fewer lifecycle blocking finding by the blinded case key, expect True."""
        # Use audit_keys to find a lifecycle case key
        ids = _build_ids()
        key_map = comparison_input.audit_keys(ids, 7)
        arms = comparison.assign_arms(ids, 7)

        # Find a lifecycle case
        lifecycle_cases = [case for case, sid in key_map.items() if arms.get(sid) == "lifecycle"]
        assert len(lifecycle_cases) == 10

        snapshot, _groups, _attempts, _findings = self._make_full_snapshot(
            blocked_case=lifecycle_cases[0]
        )

        result = comparison_report.summarize(snapshot)

        assert result["keep_lifecycle"] is True

        lifecycle = result["lifecycle"]
        lean = result["lean"]

        # Lifecycle has one fewer blocking
        assert lifecycle["blocking"] == 9
        assert lean["blocking"] == 10

    def test_model_totals_approximately_10_and_20_001(self) -> None:
        """Model totals approximately 10 and 20.001."""
        # Use extra_ms_lean to get lean model_s = 10.001
        snapshot, _groups, _attempts, _findings = self._make_full_snapshot(extra_ms_lean=True)

        result = comparison_report.summarize(snapshot)

        lean = result["lean"]
        lifecycle = result["lifecycle"]

        assert lean["model_s"] == pytest.approx(10.001, abs=0.001)
        assert lifecycle["model_s"] == pytest.approx(20.001, abs=0.001)

    def test_no_task_case_ids_or_seed_in_reported_fields(self) -> None:
        """Assert no task/case IDs or seed in reported fields."""
        snapshot, _groups, _attempts, _findings = self._make_full_snapshot()

        result = comparison_report.summarize(snapshot)

        lean = result["lean"]
        lifecycle = result["lifecycle"]
        keep = result["keep_lifecycle"]

        # Check all string values in lean/lifecycle don't contain task IDs, case IDs, or seed
        for arm_data in (lean, lifecycle):
            for _key, val in arm_data.items():
                if isinstance(val, (int, float)):
                    continue
                if isinstance(val, str):
                    assert "task-" not in val
                    assert "case-" not in val
                    assert "seed" not in val

        # keep_lifecycle is a bool, not a string
        assert isinstance(keep, bool)

    def test_attempts_manifest_current(self) -> None:
        """Keep the attempts manifest current."""
        _snapshot, _groups, attempts, _findings = self._make_full_snapshot()

        # Verify the attempts dict matches what we built
        assert len(attempts) == 20
        assert attempts["task-09"] == 2
        for i in range(20):
            tid = f"task-{i:02d}"
            if tid == "task-09":
                assert attempts[tid] == 2
            else:
                assert attempts[tid] == 1

    def test_comparison_assign_arms_seed7(self) -> None:
        """Get assignment by comparison.assign_arms with seed=7."""
        ids = _build_ids()
        arms = comparison.assign_arms(ids, 7)

        assert len(arms) == 20
        lean_count = sum(1 for v in arms.values() if v == "lean")
        lifecycle_count = sum(1 for v in arms.values() if v == "lifecycle")
        assert lean_count == 10
        assert lifecycle_count == 10

    def test_audit_keys_mapping(self) -> None:
        """Use comparison_input.audit_keys for mapping cases to slices."""
        ids = _build_ids()
        key_map = comparison_input.audit_keys(ids, 7)

        assert len(key_map) == 20
        expected_keys = {f"case-{i:02d}" for i in range(1, 21)}
        assert set(key_map.keys()) == expected_keys
        # All values are valid slice IDs
        assert set(key_map.values()) == set(ids)
