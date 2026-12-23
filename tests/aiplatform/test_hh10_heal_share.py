"""Tests for healed_share edge cases in heal_history."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
heal_history = importlib.import_module("heal_history")

heal_metrics = heal_history.heal_metrics


def test_five_parked_gives_zero() -> None:
    """Five parked cases and none healed gives healed_share 0.0."""
    rows = [
        ("p1", "parked", 1, None),
        ("p2", "parked", 1, None),
        ("p3", "parked", 1, None),
        ("p4", "parked", 1, None),
        ("p5", "parked", 1, None),
    ]
    result = heal_metrics(rows)
    assert result["healed_share"] == 0.0


def test_one_flaky_gives_zero() -> None:
    """One flaky row gives healed_share 0.0."""
    rows = [("f1", "flaky", 2, None)]
    result = heal_metrics(rows)
    assert result["healed_share"] == 0.0


def test_one_healed_three_parked() -> None:
    """One healed and three parked gives healed_share 0.25."""
    rows = [
        ("h1", "healed", 1, 10),
        ("p1", "parked", 1, None),
        ("p2", "parked", 1, None),
        ("p3", "parked", 1, None),
    ]
    result = heal_metrics(rows)
    assert result["healed_share"] == 0.25


def test_only_open_awaiting_not_reproduced_gives_none() -> None:
    """Only open, awaiting_install and not_reproduced rows give None."""
    rows = [
        ("o1", "open", 1, None),
        ("a1", "awaiting_install", 1, None),
        ("n1", "not_reproduced", 1, None),
    ]
    result = heal_metrics(rows)
    assert result["healed_share"] is None


def test_no_rows_gives_none() -> None:
    """No rows give healed_share None."""
    result = heal_metrics([])
    assert result["healed_share"] is None


def test_healed_with_true_raises() -> None:
    """A healed row with True for seconds_to_green raises ValueError."""
    rows = [("h1", "healed", 1, True)]
    with pytest.raises(ValueError):
        heal_metrics(rows)


def test_healed_with_false_raises() -> None:
    """A healed row with False for seconds_to_green raises ValueError."""
    rows = [("h1", "healed", 1, False)]
    with pytest.raises(ValueError):
        heal_metrics(rows)
