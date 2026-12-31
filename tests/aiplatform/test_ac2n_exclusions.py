"""Tests for risk_mix exclusion handling of unrelated rows.

Pure computation tests covering foreign lanes, infra, review jobs,
missing ids, list risks and mixed valid/invalid data.
"""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_mix = importlib.import_module("slot_mix")

RISKS = {
    "t1": "R0",
    "t2": "R1",
    "t3": "R2",
    "t4": "R0",
    "t5": "R1",
    "t6": "R2",
}


def _row(
    id: str = "t1",
    job: str = "code",
    lane: str = "local",
    result: str = "review",
    attempt: int = 1,
) -> dict[str, object]:
    return {"id": id, "job": job, "lane": lane, "result": result, "attempt": attempt}


def test_good_with_foreign_lane_returns_counts() -> None:
    """Test good row mixed with foreign lane returns valid counts."""
    rows = [
        _row("t1", result="review"),
        _row("t2", lane="remote"),
    ]
    assert slot_mix.risk_mix(rows, RISKS) == {"R0": (1, 1)}


def test_good_with_infra_result_returns_counts() -> None:
    """Test good row mixed with infra result returns valid counts."""
    rows = [
        _row("t1", result="review"),
        _row("t2", result="infra"),
    ]
    assert slot_mix.risk_mix(rows, RISKS) == {"R0": (1, 1)}


def test_good_with_review_job_returns_counts() -> None:
    """Test good row mixed with review job returns valid counts."""
    rows = [
        _row("t1", result="review"),
        _row("t2", job="review"),
    ]
    assert slot_mix.risk_mix(rows, RISKS) == {"R0": (1, 1)}


def test_mixed_foreign_jobs_lanes_retry_and_infra() -> None:
    """Test single valid attempt mixed with foreign jobs, lanes, retry and infra."""
    rows = [
        _row("t1", result="review"),
        _row("t2", lane="remote"),
        _row("t3", result="infra"),
        _row("t4", job="review"),
        _row("t5", result="review", attempt=2),
        _row("t6", result="infra"),
    ]
    assert slot_mix.risk_mix(rows, RISKS) == {"R0": (1, 1)}


def test_missing_id_uses_safe_get() -> None:
    """Test row without id key does not raise KeyError."""
    row: dict[str, object] = {"job": "code", "lane": "local", "result": "review", "attempt": 1}
    rows = [row]
    assert slot_mix.risk_mix(rows, RISKS) is None


def test_list_risk_ignored() -> None:
    """Test list-typed risk value in risks mapping is ignored."""
    list_risks: dict[str, object] = {"t1": ["R0"]}
    rows = [_row("t1", result="review")]
    assert slot_mix.risk_mix(rows, list_risks) is None


def test_normal_path_all_three_risks() -> None:
    """Test normal path with all three risk levels."""
    rows = [
        _row("t1", result="review"),
        _row("t2", result="failed"),
        _row("t3", result="review"),
    ]
    assert slot_mix.risk_mix(rows, RISKS) == {
        "R0": (1, 1),
        "R1": (1, 0),
        "R2": (1, 1),
    }


def test_normal_path_exact_counts() -> None:
    """Test normal path with exact integer counts across risks."""
    rows = [
        _row("t1", result="review"),
        _row("t2", result="review"),
        _row("t3", result="failed"),
        _row("t4", result="review"),
        _row("t5", result="review"),
        _row("t6", result="review"),
    ]
    assert slot_mix.risk_mix(rows, RISKS) == {
        "R0": (2, 2),
        "R1": (2, 2),
        "R2": (2, 1),
    }
