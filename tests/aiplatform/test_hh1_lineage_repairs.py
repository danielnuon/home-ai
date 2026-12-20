"""Tests for heal_history.repair_counts — counting unique automatic interventions."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import importlib

heal_history = importlib.import_module("heal_history")


# --- repeated split ---
def test_repeated_split() -> None:
    """Two split events on the same root count as two interventions."""
    events = [
        ("root-1", "act-a", "split"),
        ("root-1", "act-b", "split"),
    ]
    assert heal_history.repair_counts(events) == {"root-1": 2}


# --- parent plus sibling repair ---
def test_parent_plus_sibling_repair() -> None:
    """A repair_spec on the parent and a split on a sibling both count."""
    events = [
        ("root-1", "act-a", "repair_spec"),
        ("root-1", "act-b", "split"),
    ]
    assert heal_history.repair_counts(events) == {"root-1": 2}


# --- two independent roots ---
def test_two_independent_roots() -> None:
    """Each root is counted independently."""
    events = [
        ("root-1", "act-a", "split"),
        ("root-2", "act-b", "repair_spec"),
    ]
    assert heal_history.repair_counts(events) == {"root-1": 1, "root-2": 1}


# --- first retry ---
def test_first_retry() -> None:
    """A retry event does not consume an intervention."""
    events = [
        ("root-1", "act-a", "retry"),
    ]
    assert heal_history.repair_counts(events) == {"root-1": 0}


# --- backoff ---
def test_backoff() -> None:
    """A backoff event does not consume an intervention."""
    events = [
        ("root-1", "act-a", "backoff"),
    ]
    assert heal_history.repair_counts(events) == {"root-1": 0}


# --- invalid action ---
def test_invalid_action() -> None:
    """An unknown kind raises ValueError."""
    events = [
        ("root-1", "act-a", "unknown_kind"),
    ]
    with pytest.raises(ValueError):
        heal_history.repair_counts(events)


# --- duplicate conflicts ---
def test_duplicate_conflicts() -> None:
    """Same action id attributed to different roots raises ValueError."""
    events = [
        ("root-1", "act-a", "split"),
        ("root-2", "act-a", "split"),
    ]
    with pytest.raises(ValueError):
        heal_history.repair_counts(events)


# --- generator ordering ---
def test_generator_ordering() -> None:
    """A generator input is consumed correctly (one-shot)."""

    def gen() -> None:
        yield ("root-1", "act-a", "split")
        yield ("root-1", "act-b", "repair_spec")

    assert heal_history.repair_counts(gen()) == {"root-1": 2}
