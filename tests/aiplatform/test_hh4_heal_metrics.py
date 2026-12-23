"""Tests for heal_metrics in heal_history."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
heal_history = importlib.import_module("heal_history")

heal_metrics = heal_history.heal_metrics


def test_empty_rows() -> None:
    """Empty input returns zero counts and None aggregates."""
    result = heal_metrics([])
    assert result["open"] == 0
    assert result["awaiting_install"] == 0
    assert result["healed"] == 0
    assert result["flaky"] == 0
    assert result["parked"] == 0
    assert result["not_reproduced"] == 0
    assert result["attempts"] == 0
    assert result["healed_share"] is None
    assert result["median_s"] is None


def test_all_states() -> None:
    """Every state appears exactly once."""
    rows = [
        ("a1", "open", 1, None),
        ("a2", "awaiting_install", 2, None),
        ("a3", "healed", 3, 10),
        ("a4", "flaky", 4, None),
        ("a5", "parked", 5, None),
        ("a6", "not_reproduced", 6, None),
    ]
    result = heal_metrics(rows)
    assert result["open"] == 1
    assert result["awaiting_install"] == 1
    assert result["healed"] == 1
    assert result["flaky"] == 1
    assert result["parked"] == 1
    assert result["not_reproduced"] == 1
    assert result["attempts"] == 21
    assert result["healed_share"] == 1 / 3
    assert result["median_s"] == 10


def test_two_healed_durations() -> None:
    """Two healed rows produce the correct median."""
    rows = [
        ("h1", "healed", 1, 4),
        ("h2", "healed", 2, 6),
    ]
    result = heal_metrics(rows)
    assert result["healed"] == 2
    assert result["attempts"] == 3
    assert result["healed_share"] == 1.0
    assert result["median_s"] == 5.0


def test_zero_elapsed() -> None:
    """Healed with zero seconds_to_green is valid."""
    rows = [("z1", "healed", 0, 0)]
    result = heal_metrics(rows)
    assert result["healed"] == 1
    assert result["median_s"] == 0


def test_duplicate_ids() -> None:
    """Duplicate case_id raises ValueError."""
    rows = [("dup", "open", 1, None), ("dup", "healed", 2, 5)]
    with pytest.raises(ValueError):
        heal_metrics(rows)


def test_bool_attempts() -> None:
    """Bool attempts are rejected."""
    rows = [("b1", "open", True, None)]
    with pytest.raises(ValueError):
        heal_metrics(rows)


def test_negative_attempts() -> None:
    """Negative attempts raise ValueError."""
    rows = [("n1", "open", -1, None)]
    with pytest.raises(ValueError):
        heal_metrics(rows)


def test_missing_elapsed_for_healed() -> None:
    """Healed row without seconds_to_green raises ValueError."""
    rows = [("h1", "healed", 1, None)]
    with pytest.raises(ValueError):
        heal_metrics(rows)


def test_elapsed_for_non_healed() -> None:
    """Non-healed row with seconds_to_green raises ValueError."""
    rows = [("o1", "open", 1, 5)]
    with pytest.raises(ValueError):
        heal_metrics(rows)


def test_unknown_state() -> None:
    """Unknown state raises ValueError."""
    rows = [("u1", "unknown", 1, None)]
    with pytest.raises(ValueError):
        heal_metrics(rows)


def test_generator_input() -> None:
    """Generator (lazy iterable) works correctly."""

    def gen() -> None:
        yield ("g1", "healed", 1, 10)
        yield ("g2", "parked", 2, None)

    result = heal_metrics(gen())
    assert result["healed"] == 1
    assert result["parked"] == 1
    assert result["attempts"] == 3
    assert result["healed_share"] == 0.5
    assert result["median_s"] == 10


def test_blank_case_id() -> None:
    """Blank case_id raises ValueError."""
    rows = [("", "open", 1, None)]
    with pytest.raises(ValueError):
        heal_metrics(rows)


def test_terminal_share_none() -> None:
    """No terminal cases yields healed_share None."""
    rows = [("o1", "open", 1, None), ("n1", "not_reproduced", 2, None)]
    result = heal_metrics(rows)
    assert result["healed_share"] is None


def test_only_healed_share() -> None:
    """Only healed rows yield healed_share 1.0."""
    rows = [("h1", "healed", 1, 5)]
    result = heal_metrics(rows)
    assert result["healed_share"] == 1.0


def test_negative_elapsed() -> None:
    """Negative seconds_to_green raises ValueError."""
    rows = [("n1", "healed", 1, -1)]
    with pytest.raises(ValueError):
        heal_metrics(rows)


def test_space_case_id_after_valid() -> None:
    """Space-only case_id raises ValueError after a valid record."""
    rows = [("v1", "open", 1, None), ("   ", "healed", 2, 5)]
    with pytest.raises(ValueError):
        heal_metrics(rows)


def test_tab_case_id_after_valid() -> None:
    """Tab-only case_id raises ValueError after a valid record."""
    rows = [("v1", "open", 1, None), ("\t", "healed", 2, 5)]
    with pytest.raises(ValueError):
        heal_metrics(rows)
