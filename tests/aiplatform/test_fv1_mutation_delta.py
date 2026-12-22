"""Tests for scripts/local-coder/verification.improves.

Offline tests covering empty, missing/added ids, swapped-only kills,
tied, below threshold, exactly four of five, non-bools, order
independence and rounding below (1599/2000).
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
verification = __import__("importlib").import_module("verification")


def test_empty_base_raises() -> None:
    """Empty base mapping raises ValueError."""
    with pytest.raises(ValueError, match="non-empty"):
        verification.improves({}, {"a": True})


def test_empty_proposed_raises() -> None:
    """Empty proposed mapping raises ValueError."""
    with pytest.raises(ValueError, match="non-empty"):
        verification.improves({"a": True}, {})


def test_missing_ids_raises() -> None:
    """Missing ids in proposed raises ValueError."""
    with pytest.raises(ValueError, match="identical"):
        verification.improves({"a": True, "b": False}, {"a": True})


def test_added_ids_raises() -> None:
    """Added ids in proposed raises ValueError."""
    with pytest.raises(ValueError, match="identical"):
        verification.improves({"a": True}, {"a": True, "b": False})


def test_swapped_only_kills_returns_false() -> None:
    """Swapped-only kills (same count) returns False."""
    base = {"a": True, "b": False}
    proposed = {"a": False, "b": True}
    assert verification.improves(base, proposed) is False


def test_tied_kills_returns_false() -> None:
    """Tied kill counts returns False."""
    base = {"a": True, "b": True}
    proposed = {"a": True, "b": True}
    assert verification.improves(base, proposed) is False


def test_below_threshold_returns_false() -> None:
    """Below threshold kill rate returns False."""
    base = {"a": False, "b": False, "c": False, "d": False, "e": False}
    proposed = {"a": True, "b": False, "c": False, "d": False, "e": False}
    assert verification.improves(base, proposed) is False


def test_exactly_four_of_five_returns_true() -> None:
    """Exactly four of five kills (0.8) returns True when base is lower."""
    base = {"a": False, "b": False, "c": False, "d": False, "e": False}
    proposed = {"a": True, "b": True, "c": True, "d": True, "e": False}
    assert verification.improves(base, proposed) is True


def test_non_bool_values_raises() -> None:
    """Non-bool values raise ValueError."""
    with pytest.raises(ValueError, match="non-bool"):
        verification.improves({"a": 1}, {"a": True})


def test_non_bool_values_raises_proposed() -> None:
    """Non-bool values in proposed raise ValueError."""
    with pytest.raises(ValueError, match="non-bool"):
        verification.improves({"a": True}, {"a": 1})


def test_blank_key_raises() -> None:
    """Blank key raises ValueError."""
    with pytest.raises(ValueError, match="blank key"):
        verification.improves({"": True}, {"a": True})


def test_blank_key_raises_proposed() -> None:
    """Blank key in proposed raises ValueError."""
    with pytest.raises(ValueError, match="blank key"):
        verification.improves({"a": True}, {"": True})


def test_order_independence() -> None:
    """Order independence: same keys produce same result."""
    base = {"a": False, "b": False, "c": False, "d": False, "e": False}
    proposed = {"e": True, "d": True, "c": True, "b": True, "a": False}
    assert verification.improves(base, proposed) is True


def test_rounding_below_threshold() -> None:
    """Rounding below (1599/2000 = 0.7995) returns False."""
    base = {f"m{i}": False for i in range(2000)}
    proposed = {f"m{i}": (i < 1599) for i in range(2000)}
    assert verification.improves(base, proposed) is False
