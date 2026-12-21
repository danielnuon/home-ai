"""Tests for seed_schedule.catch_history."""

import importlib
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
seed_schedule = importlib.import_module("seed_schedule")


def _make_rows(
    days: list[date],
    ids: list[str],
    caught: list[bool],
) -> list[tuple[date, str, bool]]:
    """Helper to build rows from parallel lists."""
    return list(zip(days, ids, caught, strict=False))


def test_empty_input() -> None:
    """Empty input returns empty list."""
    result = seed_schedule.catch_history([])
    assert result == []


def test_fewer_than_window() -> None:
    """Fewer than SEEDED_WINDOW rows returns all in order."""
    rows = _make_rows(
        [date(2025, 1, i) for i in range(1, 6)],
        [f"id{i}" for i in range(1, 6)],
        [True, False, True, True, False],
    )
    result = seed_schedule.catch_history(rows)
    assert result == [True, False, True, True, False]


def test_reordered_dates() -> None:
    """Rows out of order are sorted by day."""
    rows = _make_rows(
        [date(2025, 1, 3), date(2025, 1, 1), date(2025, 1, 2)],
        ["id3", "id1", "id2"],
        [True, False, True],
    )
    result = seed_schedule.catch_history(rows)
    assert result == [False, True, True]


def test_stable_same_day_order() -> None:
    """Same-day rows preserve their original order."""
    rows = _make_rows(
        [date(2025, 1, 1), date(2025, 1, 1), date(2025, 1, 1)],
        ["id1", "id2", "id3"],
        [True, False, True],
    )
    result = seed_schedule.catch_history(rows)
    assert result == [True, False, True]


def test_same_seed_across_days() -> None:
    """Same seed id on different days is kept separately."""
    rows = _make_rows(
        [date(2025, 1, 1), date(2025, 1, 2), date(2025, 1, 3)],
        ["id1", "id1", "id1"],
        [True, False, True],
    )
    result = seed_schedule.catch_history(rows)
    assert result == [True, False, True]


def test_same_day_duplicate_keeps_first() -> None:
    """Duplicate (day, id) keeps the first value."""
    rows = _make_rows(
        [date(2025, 1, 1), date(2025, 1, 1)],
        ["id1", "id1"],
        [True, True],
    )
    result = seed_schedule.catch_history(rows)
    assert result == [True]


def test_same_day_duplicate_conflict_raises() -> None:
    """Conflicting duplicate raises ValueError."""
    rows = _make_rows(
        [date(2025, 1, 1), date(2025, 1, 1)],
        ["id1", "id1"],
        [True, False],
    )
    with pytest.raises(ValueError, match="conflicting"):
        seed_schedule.catch_history(rows)


def test_blank_id_raises() -> None:
    """Blank seed id raises ValueError."""
    rows = _make_rows([date(2025, 1, 1)], [""], [True])
    with pytest.raises(ValueError, match="blank"):
        seed_schedule.catch_history(rows)


def test_non_bool_raises() -> None:
    """Non-bool caught value raises ValueError."""
    rows = _make_rows([date(2025, 1, 1)], ["id1"], [1])
    with pytest.raises(ValueError, match="bool"):
        seed_schedule.catch_history(rows)


def test_seeded_window_exactly_30() -> None:
    """Exactly 30 rows returns all 30."""
    rows = _make_rows(
        [date(2025, 1, i) for i in range(1, 31)],
        [f"id{i}" for i in range(1, 31)],
        [True] * 30,
    )
    result = seed_schedule.catch_history(rows)
    assert len(result) == 30
    assert all(result)


def test_seeded_window_31_returns_30() -> None:
    """31 rows returns only the newest 30."""
    rows = _make_rows(
        [date(2025, 1, i) for i in range(1, 32)],
        [f"id{i}" for i in range(1, 32)],
        [True] * 31,
    )
    result = seed_schedule.catch_history(rows)
    assert len(result) == 30
    assert result == [True] * 30


def test_brake_7_of_10_catches() -> None:
    """Brake with 7/10 catches passes rate check (0.70 >= 0.70)."""
    from merge_policy import brake

    rows = _make_rows(
        [date(2025, 1, i) for i in range(1, 11)],
        [f"id{i}" for i in range(1, 11)],
        [True] * 7 + [False] * 3,
    )
    caught = seed_schedule.catch_history(rows)
    braked, reason = brake([], caught)
    assert braked is False
    assert reason == ""


def test_brake_6_of_10_catches() -> None:
    """Brake with 6/10 catches (below SEEDED_MIN_RATE=0.70)."""
    from merge_policy import brake

    rows = _make_rows(
        [date(2025, 1, i) for i in range(1, 11)],
        [f"id{i}" for i in range(1, 11)],
        [True] * 6 + [False] * 4,
    )
    caught = seed_schedule.catch_history(rows)
    braked, reason = brake([], caught)
    assert braked is True
    assert reason == "reviewer caught 6 of 10 seeded defects"


def test_brake_below_min_samples() -> None:
    """Brake with fewer than SEEDED_MIN_SAMPLES returns not measured."""
    from merge_policy import brake

    rows = _make_rows(
        [date(2025, 1, i) for i in range(1, 6)],
        [f"id{i}" for i in range(1, 6)],
        [True] * 5,
    )
    caught = seed_schedule.catch_history(rows)
    braked, reason = brake([], caught)
    assert braked is True
    assert reason == "reviewer not yet measured"


def test_31_plus_samples() -> None:
    """31+ samples: only newest SEEDED_WINDOW returned."""
    rows = _make_rows(
        [date(2025, 1, i) for i in range(1, 32)] + [date(2025, 2, i) for i in range(1, 6)],
        [f"id{i}" for i in range(1, 36)],
        [i % 3 != 0 for i in range(1, 36)],
    )
    result = seed_schedule.catch_history(rows)
    assert len(result) == 30
    expected = [i % 3 != 0 for i in range(6, 36)]
    assert result == expected


def test_whitespace_id_raises() -> None:
    """Whitespace-only seed id raises ValueError."""
    rows = _make_rows([date(2025, 1, 1)], ["   "], [True])
    with pytest.raises(ValueError, match="blank"):
        seed_schedule.catch_history(rows)


def test_none_caught_raises() -> None:
    """None as caught value raises ValueError."""
    rows = _make_rows([date(2025, 1, 1)], ["id1"], [None])
    with pytest.raises(ValueError, match="bool"):
        seed_schedule.catch_history(rows)


def test_conflicting_duplicate_raises_exact_message() -> None:
    """Conflicting booleans on same date and id raise ValueError with exact message."""
    rows = _make_rows(
        [date(2025, 1, 1), date(2025, 1, 1)],
        ["id1", "id1"],
        [True, False],
    )
    with pytest.raises(ValueError) as exc_info:
        seed_schedule.catch_history(rows)
    assert str(exc_info.value) == "conflicting duplicate for (2025-01-01, id1)"
