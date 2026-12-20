"""Tests for seed_schedule.select_seeds."""

import importlib
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
seed_schedule = importlib.import_module("seed_schedule")


def test_basic_three_ids() -> None:
    """Three ids return in sorted order."""
    result = seed_schedule.select_seeds(["c", "a", "b"], date(2025, 1, 1))
    assert result == ("a", "b", "c")


def test_reordered_inputs_with_duplicates() -> None:
    """Reordered inputs including duplicates produce the same result."""
    result1 = seed_schedule.select_seeds(["c", "a", "b"], date(2025, 1, 1))
    result2 = seed_schedule.select_seeds(["a", "b", "c", "a", "b"], date(2025, 1, 1))
    assert result1 == result2


def test_single_use_iterator() -> None:
    """Single-use iterators work correctly."""
    result = seed_schedule.select_seeds(iter(["x", "y", "z"]), date(2025, 1, 1))
    assert result == ("x", "y", "z")


def test_first_day() -> None:
    """First day starts at index 0."""
    result = seed_schedule.select_seeds(["a", "b", "c", "d", "e"], date(2025, 1, 1))
    # ordinal 739252, start = (3*739251)%5 = 3
    assert result == ("d", "e", "a")


def test_year_rollover() -> None:
    """Year boundary rotation is deterministic."""
    result = seed_schedule.select_seeds(["a", "b", "c", "d", "e"], date(2026, 1, 1))
    # ordinal 739617, start = (3*739616)%5 = 3
    assert result == ("d", "e", "a")


def test_leap_day_rollover() -> None:
    """Leap day rotation is deterministic."""
    result = seed_schedule.select_seeds(["a", "b", "c", "d", "e"], date(2024, 2, 29))
    # ordinal 738945, start = (3*738944)%5 = 2
    assert result == ("c", "d", "e")


def test_pool_not_divisible_by_three() -> None:
    """A pool not divisible by three still cycles correctly."""
    result = seed_schedule.select_seeds(["a", "b", "c", "d", "e", "f", "g"], date(2025, 1, 1))
    # ordinal 739252, start = (3*739251)%7 = 6
    assert result == ("g", "a", "b")
    result2 = seed_schedule.select_seeds(["a", "b", "c", "d", "e", "f", "g"], date(2025, 1, 2))
    # ordinal 739253, start = (3*739252)%7 = 2
    assert result2 == ("c", "d", "e")


def test_full_coverage_no_duplicates_first_five_days_15_ids() -> None:
    """15 ids, first five days: 15 distinct ids, no duplicates."""
    ids = [f"id{i:02d}" for i in range(15)]
    seen: set[str] = set()
    for i in range(5):
        d = date(2025, 1, 1) + timedelta(days=i)
        result = seed_schedule.select_seeds(ids, d)
        for item in result:
            assert item not in seen, f"duplicate {item}"
            seen.add(item)
    assert len(seen) == 15


def test_blank_entry_raises_value_error() -> None:
    """Blank entry raises ValueError."""
    with pytest.raises(ValueError, match="blank"):
        seed_schedule.select_seeds(["a", "", "c"], date(2025, 1, 1))


def test_too_few_distinct_ids_raises() -> None:
    """Fewer than three distinct ids raises ValueError."""
    with pytest.raises(ValueError, match="need at least 3"):
        seed_schedule.select_seeds(["a", "b"], date(2025, 1, 1))


def test_whitespace_only_name_raises_value_error() -> None:
    """Whitespace-only seed name raises ValueError matching blank."""
    with pytest.raises(ValueError, match="blank"):
        seed_schedule.select_seeds(["a", "b", "c", "   "], date(2025, 1, 1))


def test_generator_too_few_distinct_ids_raises() -> None:
    """Generator with three total entries but only two distinct ids raises ValueError."""
    with pytest.raises(ValueError, match="need at least 3"):
        seed_schedule.select_seeds(iter(["a", "b", "a"]), date(2025, 1, 1))
