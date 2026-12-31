"""Offline tests for slot_mix.risk_mix.

Pure computation tests covering edge cases from the collections edge-cases catalog.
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


def test_single_use_generators_all_three_risks() -> None:
    """Test single-use generators with all three risks."""
    rows = [
        _row("t1", result="review"),
        _row("t2", result="failed"),
        _row("t3", result="review"),
    ]
    gen = (r for r in rows)
    assert slot_mix.risk_mix(gen, RISKS) == {
        "R0": (1, 1),
        "R1": (1, 0),
        "R2": (1, 1),
    }


def test_repeated_review_on_retry() -> None:
    """Test repeated review on retry."""
    rows = [
        _row("t1", result="review", attempt=1),
        _row("t1", result="review", attempt=2),
    ]
    assert slot_mix.risk_mix(rows, RISKS) == {"R0": (1, 1)}


def test_foreign_lane() -> None:
    """Test foreign lane is ignored."""
    rows = [_row(lane="remote")]
    assert slot_mix.risk_mix(rows, RISKS) is None


def test_infra_result() -> None:
    """Test infra result is ignored."""
    rows = [_row(result="infra")]
    assert slot_mix.risk_mix(rows, RISKS) is None


def test_review_job() -> None:
    """Test review job is ignored."""
    rows = [_row(job="review")]
    assert slot_mix.risk_mix(rows, RISKS) is None


def test_missing_attempt() -> None:
    """Test missing attempt returns None."""
    rows = [_row(attempt=None)]
    assert slot_mix.risk_mix(rows, RISKS) is None


def test_true_attempt() -> None:
    """Test True as attempt is rejected."""
    rows = [_row(attempt=True)]
    assert slot_mix.risk_mix(rows, RISKS) is None


def test_zero_attempt() -> None:
    """Test zero attempt is rejected."""
    rows = [_row(attempt=0)]
    assert slot_mix.risk_mix(rows, RISKS) is None


def test_duplicate_first() -> None:
    """Test duplicate first attempt id returns None."""
    rows = [
        _row("t1", result="review"),
        _row("t1", result="failed"),
    ]
    assert slot_mix.risk_mix(rows, RISKS) is None


def test_unhashable_id() -> None:
    """Test unhashable id returns None."""
    rows = [_row(id=[1, 2])]
    assert slot_mix.risk_mix(rows, RISKS) is None


def test_missing_risk() -> None:
    """Test missing risk returns None."""
    rows = [_row("unknown")]
    assert slot_mix.risk_mix(rows, RISKS) is None


def test_unsafe_string() -> None:
    """Test unsafe string id returns None."""
    rows = [_row(id="")]
    assert slot_mix.risk_mix(rows, RISKS) is None


def test_no_matches() -> None:
    """Test no matching rows returns None."""
    rows = [_row(job="draft")]
    assert slot_mix.risk_mix(rows, RISKS) is None


def test_exact_counts() -> None:
    """Assert exact integer counts."""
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


def test_non_mapping_row() -> None:
    """Test non-mapping rows return None."""
    rows = [1, 2, 3]
    assert slot_mix.risk_mix(rows, RISKS) is None


def test_empty_rows() -> None:
    """Test empty rows returns None."""
    assert slot_mix.risk_mix([], RISKS) is None


def test_mixed_valid_invalid() -> None:
    """Test mix of valid and invalid rows."""
    rows = [
        _row("t1", result="review"),
        _row("t2", result="failed"),
    ]
    assert slot_mix.risk_mix(rows, RISKS) == {
        "R0": (1, 1),
        "R1": (1, 0),
    }
