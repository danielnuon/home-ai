"""Parametrized truth table for repair_path.proposal across all documented causes."""

import sys
from pathlib import Path

import pytest

_LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_LOCAL_CODER))
from heal import MAX_REPAIRS
from repair_path import proposal

# ── helpers ──────────────────────────────────────────────────────────────


def _events(count: int, kind: str = "repair_spec") -> list[tuple[str, str, str]]:
    return [("root", f"act{i}_{kind}", kind) for i in range(count)]


# ── first-failure table: every cause → expected action at count 0 ─────────


@pytest.mark.parametrize(
    "cause,expected",
    [
        ("steps", "retry_more_steps"),
        ("outside_paths", "retry_with_files"),
        ("no_change", "retry_with_message"),
        ("check_failed", "retry_with_output"),
        ("overflow", "split"),
        ("spec_error", "repair_spec"),
        ("infra", "backoff"),
        ("unknown_cause", "park"),
    ],
)
def test_first_failure_all_causes(cause: str, expected: str) -> None:
    """First failure of every cause returns the mapped action (infra is backoff)."""
    assert proposal("root", cause, second_failure=False, events=[]) == expected


# ── second-failure: causes that get remapped to overflow ─────────────────


@pytest.mark.parametrize(
    "cause,expected",
    [
        ("steps", "split"),
        ("no_change", "split"),
        ("check_failed", "split"),
        ("outside_paths", "split"),
    ],
)
def test_second_failure_remaps_to_overflow(cause: str, expected: str) -> None:
    """Second failure of documented causes remaps cause to overflow → split."""
    assert proposal("root", cause, second_failure=True, events=[]) == expected


# ── second-failure with count >= MAX_REPAIRS → park ──────────────────────


@pytest.mark.parametrize("cause", ["steps", "no_change", "check_failed", "outside_paths"])
def test_second_failure_parks_at_cap(cause: str) -> None:
    """Second failure with enough prior repairs parks instead of splitting."""
    ev = _events(MAX_REPAIRS, "repair_spec")
    assert proposal("root", cause, second_failure=True, events=ev) == "park"


# ── retry and backoff entries never spend the cap ────────────────────────


def test_retry_backoff_entries_never_spend_cap() -> None:
    """Retry and backoff event kinds contribute zero to the repair count."""
    ev = _events(2, "retry") + _events(2, "backoff")
    assert proposal("root", "steps", second_failure=False, events=ev) == "retry_more_steps"


# ── two distinct repairs under same root; infra escapes parking ──────────


def test_two_repairs_under_root_infra_escapes_parking() -> None:
    """Two repair_spec events cap the root; backoff events do not."""
    ev = _events(2, "repair_spec") + _events(2, "backoff")
    assert proposal("root", "steps", second_failure=False, events=ev) == "park"
    # infra/backoff events did not push past the cap
    assert proposal("root", "infra", second_failure=False, events=ev) == "backoff"


# ── repeated action id changes kind → rejected ───────────────────────────


def test_repeated_action_id_with_changed_kind_rejected() -> None:
    """An action_id reused with a different kind raises ValueError."""
    ev: list[tuple[str, str, str]] = [
        ("root", "a1", "repair_spec"),
        ("root", "a1", "split"),
    ]
    with pytest.raises(ValueError):
        proposal("root", "steps", second_failure=False, events=ev)
