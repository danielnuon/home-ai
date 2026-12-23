"""Tests for next_action in scripts/local-coder/heal.py."""

import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import heal  # noqa: E402


def test_actions_cause_with_zero_repairs() -> None:
    """Each ACTIONS cause with lineage_repairs 0 gives its action."""
    for cause, action in heal.ACTIONS.items():
        assert heal.next_action(cause, 0) == action


def test_actions_cause_with_one_repairs() -> None:
    """Each ACTIONS cause with lineage_repairs 1 gives its action."""
    for cause, action in heal.ACTIONS.items():
        assert heal.next_action(cause, 1) == action


def test_non_infra_with_two_repairs_gives_park() -> None:
    """Any cause other than 'infra' with lineage_repairs 2 gives 'park'."""
    for cause in heal.ACTIONS:
        if cause != "infra":
            assert heal.next_action(cause, 2) == "park"


def test_non_infra_with_five_repairs_gives_park() -> None:
    """Any cause other than 'infra' with lineage_repairs 5 gives 'park'."""
    for cause in heal.ACTIONS:
        if cause != "infra":
            assert heal.next_action(cause, 5) == "park"


def test_infra_with_zero_repairs_gives_backoff() -> None:
    """'infra' gives 'backoff' with 0 repairs."""
    assert heal.next_action("infra", 0) == "backoff"


def test_infra_with_nine_repairs_gives_backoff() -> None:
    """'infra' gives 'backoff' with 9 repairs."""
    assert heal.next_action("infra", 9) == "backoff"


def test_unknown_cause_with_zero_repairs_gives_park() -> None:
    """An unknown cause gives 'park' with 0 repairs."""
    assert heal.next_action("unknown_cause", 0) == "park"


def test_negative_repairs_raises_value_error() -> None:
    """lineage_repairs -1 raises ValueError."""
    with pytest.raises(ValueError):
        heal.next_action("steps", -1)
