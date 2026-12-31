"""Tests for repair_path.proposal – offline lineage decisions."""

import sys
from collections.abc import Iterable
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))

import importlib

repair_path = importlib.import_module("repair_path")

# ── helpers ──────────────────────────────────────────────────────────────


def _events(root: str, kind: str, n: int = 1) -> list[tuple[str, str, str]]:
    """Build *n* events for *root* with the given *kind*."""
    return [(root, f"{kind}_{i}", kind) for i in range(n)]


# ── first-decision table ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    "cause,expected",
    [
        ("steps", "retry_more_steps"),
        ("outside_paths", "retry_with_files"),
        ("no_change", "retry_with_message"),
        ("check_failed", "retry_with_output"),
        ("spec_error", "repair_spec"),
        ("infra", "backoff"),
    ],
)
def test_first_decision(cause: str, expected: str) -> None:
    """First failure maps cause to the correct action."""
    events: list[tuple[str, str, str]] = []
    assert repair_path.proposal("r1", cause, second_failure=False, events=events) == expected


# ── second-failure table ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    "cause,expected",
    [
        ("steps", "split"),
        ("outside_paths", "split"),
        ("no_change", "split"),
        ("check_failed", "split"),
    ],
)
def test_second_failure_overflow(cause: str, expected: str) -> None:
    """A second failure of steps/no_change/check_failed/outside_paths
    uses overflow → split (count is 0, so split not park).
    """
    events: list[tuple[str, str, str]] = []
    assert repair_path.proposal("r1", cause, second_failure=True, events=events) == expected


# ── duplicated split counted once ────────────────────────────────────────


def test_duplicated_split_counted_once() -> None:
    """Two split events with the same action_id count as one intervention."""
    events = [("r1", "split_a", "split"), ("r1", "split_a", "split")]
    assert (
        repair_path.proposal("r1", "steps", second_failure=False, events=events)
        == "retry_more_steps"
    )


# ── repairs for other roots ignored ─────────────────────────────────────


def test_other_roots_ignored() -> None:
    """Events for a different root do not affect *root*'s count."""
    events = _events("r2", "split", 3)
    assert (
        repair_path.proposal("r1", "steps", second_failure=False, events=events)
        == "retry_more_steps"
    )


# ── third intervention parked ───────────────────────────────────────────


def test_third_intervention_parked() -> None:
    """A third intervention (count == 2) parks."""
    events = _events("r1", "split", 2)
    assert repair_path.proposal("r1", "steps", second_failure=False, events=events) == "park"


# ── infrastructure still eligible ───────────────────────────────────────


def test_infra_still_eligible() -> None:
    """infra cause always returns backoff regardless of count."""
    events = _events("r1", "split", 5)
    assert repair_path.proposal("r1", "infra", second_failure=False, events=events) == "backoff"


# ── invalid types ────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "root,cause,second_failure",
    [
        (123, "steps", False),
        ("", "steps", False),
        ("r1", 42, False),
        ("r1", "", False),
        ("r1", "steps", 1),
        ("r1", "steps", None),
    ],
)
def test_invalid_types(root: object, cause: object, second_failure: object) -> None:
    """Non-string root/cause or non-bool second_failure raises ValueError."""
    with pytest.raises(ValueError):
        repair_path.proposal(root, cause, second_failure=second_failure, events=[])


# ── malformed events ────────────────────────────────────────────────────


def test_malformed_events() -> None:
    """Invalid event tuples raise ValueError."""
    events: list[tuple[str, str, str]] = [("r1", "a", "unknown_kind")]
    with pytest.raises(ValueError):
        repair_path.proposal("r1", "steps", second_failure=False, events=events)


# ── real generator for events ───────────────────────────────────────────


def test_generator_events() -> None:
    """A generator of events works the same as a list."""

    def gen() -> Iterable[tuple[str, str, str]]:
        yield ("r1", "s1", "split")

    assert (
        repair_path.proposal("r1", "steps", second_failure=False, events=gen())
        == "retry_more_steps"
    )
