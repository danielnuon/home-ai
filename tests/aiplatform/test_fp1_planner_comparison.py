"""Offline tests for planner_replay.planner_result.

Tests exact cutoff, below floor, invalid spec, zero reference,
duplicate id, 9/11 rows, single-use input, and invalid spec with independent reference.
"""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
planner_replay = importlib.import_module("planner_replay")


def _make_rows(
    ids: list[str],
    specs: list[bool],
    planner: list[bool],
    reference: list[bool],
) -> list[tuple[str, bool, bool, bool]]:
    """Build rows from parallel lists."""
    return list(zip(ids, specs, planner, reference, strict=True))


# --- exact cutoff: planner*5 == reference*4 with all valid ---
def test_exact_cutoff() -> None:
    """planner=8, reference=10 → 8*5=40, 10*4=40 → passed."""
    ids = [f"id{i}" for i in range(10)]
    specs = [True] * 10
    planner = [True] * 8 + [False, False]
    reference = [True] * 10
    result = planner_replay.planner_result(_make_rows(ids, specs, planner, reference))
    assert result == {"valid": 10, "planner": 8, "reference": 10, "passed": True}


# --- below floor: planner*5 < reference*4 ---
def test_below_floor() -> None:
    """planner=7, reference=10 → 7*5=35, 10*4=40 → not passed."""
    ids = [f"id{i}" for i in range(10)]
    specs = [True] * 10
    planner = [True] * 7 + [False] * 3
    reference = [True] * 10
    result = planner_replay.planner_result(_make_rows(ids, specs, planner, reference))
    assert result == {"valid": 10, "planner": 7, "reference": 10, "passed": False}


# --- invalid spec: not all specs valid ---
def test_invalid_spec() -> None:
    """One invalid spec → valid=9, passed=False."""
    ids = [f"id{i}" for i in range(10)]
    specs = [True] * 9 + [False]
    planner = [True] * 9 + [False]
    reference = [True] * 9 + [False]
    result = planner_replay.planner_result(_make_rows(ids, specs, planner, reference))
    assert result == {"valid": 9, "planner": 9, "reference": 9, "passed": False}


# --- zero reference ---
def test_zero_reference() -> None:
    """reference=0 → passed=False even if all valid."""
    ids = [f"id{i}" for i in range(10)]
    specs = [True] * 10
    planner = [True] * 10
    reference = [False] * 10
    result = planner_replay.planner_result(_make_rows(ids, specs, planner, reference))
    assert result == {"valid": 10, "planner": 10, "reference": 0, "passed": False}


# --- duplicate id ---
def test_duplicate_id() -> None:
    """Duplicate past_id raises ValueError."""
    ids = [f"id{i}" for i in range(9)] + ["id0"]
    specs = [True] * 10
    planner = [True] * 10
    reference = [True] * 10
    with pytest.raises(ValueError, match="Duplicate"):
        planner_replay.planner_result(_make_rows(ids, specs, planner, reference))


# --- 9 rows (too few) ---
def test_nine_rows() -> None:
    """Only 9 rows raises ValueError."""
    ids = [f"id{i}" for i in range(9)]
    specs = [True] * 9
    planner = [True] * 9
    reference = [True] * 9
    with pytest.raises(ValueError, match="Expected exactly 10"):
        planner_replay.planner_result(_make_rows(ids, specs, planner, reference))


# --- 11 rows (too many) ---
def test_eleven_rows() -> None:
    """11 rows raises ValueError."""
    ids = [f"id{i}" for i in range(11)]
    specs = [True] * 11
    planner = [True] * 11
    reference = [True] * 11
    with pytest.raises(ValueError, match="Expected exactly 10"):
        planner_replay.planner_result(_make_rows(ids, specs, planner, reference))


# --- single-use input (generator) ---
def test_single_use_input() -> None:
    """A generator (single-use iterable) works correctly."""
    ids = [f"id{i}" for i in range(10)]
    specs = [True] * 10
    planner = [True] * 10
    reference = [True] * 10
    gen = ((ids[i], specs[i], planner[i], reference[i]) for i in range(10))
    result = planner_replay.planner_result(gen)
    assert result == {"valid": 10, "planner": 10, "reference": 10, "passed": True}


# --- non-bool flag raises ValueError ---
def test_non_bool_flag() -> None:
    """Integer 1 instead of bool raises ValueError."""
    ids = [f"id{i}" for i in range(10)]
    specs = [True] * 10
    planner = [1] * 10  # type: ignore[list-item]
    reference = [True] * 10
    with pytest.raises(ValueError, match="genuine bools"):
        planner_replay.planner_result(_make_rows(ids, specs, planner, reference))


# --- invalid spec with all reference and planner true ---
def test_invalid_spec_independent_reference() -> None:
    """Ten true reference, ten true planner, one invalid spec.

    valid=9, planner=9, reference=10, passed=False.
    """
    ids = [f"id{i}" for i in range(10)]
    specs = [True] * 9 + [False]
    planner = [True] * 10
    reference = [True] * 10
    result = planner_replay.planner_result(_make_rows(ids, specs, planner, reference))
    assert result == {"valid": 9, "planner": 9, "reference": 10, "passed": False}


# --- blank id raises ValueError ---
def test_blank_id() -> None:
    """Empty string id raises ValueError."""
    ids = [f"id{i}" for i in range(9)] + [""]
    specs = [True] * 10
    planner = [True] * 10
    reference = [True] * 10
    with pytest.raises(ValueError, match="nonblank"):
        planner_replay.planner_result(_make_rows(ids, specs, planner, reference))
