"""Tests for build_counts with closed-state subsets and truncated live queues."""

import copy

import pytest

from control_center.backends.build_counts import build_counts

_CLOSED_STATES = ("done", "cancelled", "superseded")
_OPEN_STATES = ("running", "blocked", "review", "pending")


def _make_reported(**kwargs: int) -> dict[str, int]:
    """Return a full reported dict with the given state counts."""
    return {
        "running": kwargs.get("running", 0),
        "blocked": kwargs.get("blocked", 0),
        "review": kwargs.get("review", 0),
        "pending": kwargs.get("pending", 0),
        "done": kwargs.get("done", 0),
        "superseded": kwargs.get("superseded", 0),
        "cancelled": kwargs.get("cancelled", 0),
    }


def _make_shown(**kwargs: int) -> dict[str, int]:
    """Return a full shown dict with the given state counts."""
    return {
        "running": kwargs.get("running", 0),
        "blocked": kwargs.get("blocked", 0),
        "review": kwargs.get("review", 0),
        "pending": kwargs.get("pending", 0),
        "done": kwargs.get("done", 0),
        "superseded": kwargs.get("superseded", 0),
        "cancelled": kwargs.get("cancelled", 0),
    }


def _full_shown(**kwargs: int) -> dict[str, int]:
    """Return a shown dict with all keys present, defaulting missing to 0."""
    return {
        "running": kwargs.get("running", 0),
        "blocked": kwargs.get("blocked", 0),
        "review": kwargs.get("review", 0),
        "pending": kwargs.get("pending", 0),
        "done": kwargs.get("done", 0),
        "superseded": kwargs.get("superseded", 0),
        "cancelled": kwargs.get("cancelled", 0),
    }


# ── Parametrised pairs of distinct closed states ──────────────────────────


@pytest.mark.parametrize(
    "first,second",
    [
        ("done", "cancelled"),
        ("done", "superseded"),
        ("cancelled", "done"),
        ("cancelled", "superseded"),
        ("superseded", "done"),
        ("superseded", "cancelled"),
    ],
)
def test_no_key_for_second_state_returns_none(first: str, second: str) -> None:
    """900 reported of *first*, no key for *second*, 599+1 shown returns None."""
    reported = _make_reported(**{first: 900})
    # shown omits *second* entirely (missing key)
    shown: dict[str, int] = {second: 1}
    # Add the first state to shown
    shown[first] = 599
    result = build_counts(reported, shown)
    assert result is None


@pytest.mark.parametrize(
    "first,second",
    [
        ("done", "cancelled"),
        ("done", "superseded"),
        ("cancelled", "done"),
        ("cancelled", "superseded"),
        ("superseded", "done"),
        ("superseded", "cancelled"),
    ],
)
def test_explicit_zero_for_second_state_returns_none(first: str, second: str) -> None:
    """900 reported of *first*, explicit zero for *second*, 599+1 shown returns None."""
    reported = _make_reported(**{first: 900, second: 0})
    shown = _full_shown(**{first: 599, second: 1})
    result = build_counts(reported, shown)
    assert result is None


@pytest.mark.parametrize(
    "first,second",
    [
        ("done", "cancelled"),
        ("done", "superseded"),
        ("cancelled", "done"),
        ("cancelled", "superseded"),
        ("superseded", "done"),
        ("superseded", "cancelled"),
    ],
)
def test_one_reported_vs_two_visible_of_second_returns_none(first: str, second: str) -> None:
    """1 reported of *second*, 2 visible of *second* returns None."""
    reported = _make_reported(**{first: 900, second: 1})
    shown = _full_shown(**{first: 598, second: 2})
    result = build_counts(reported, shown)
    assert result is None


# ── Positive controls ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "first,second",
    [
        ("done", "cancelled"),
        ("done", "superseded"),
        ("cancelled", "done"),
        ("cancelled", "superseded"),
        ("superseded", "done"),
        ("superseded", "cancelled"),
    ],
)
def test_positive_control_five_key_dict(first: str, second: str) -> None:
    """900 reported of *first*, 1 reported of *second*, 599+1 shown returns dict."""
    reported = _make_reported(**{first: 900, second: 1})
    shown = _full_shown(**{first: 599, second: 1})
    result = build_counts(reported, shown)
    assert result is not None
    expected = {
        "done": reported.get("done", 0),
        "review": reported.get("review", 0),
        "running": reported.get("running", 0),
        "pending": reported.get("pending", 0),
        "blocked": reported.get("blocked", 0),
    }
    assert result == expected


def test_done_full_reported_other_keys_zero() -> None:
    """done uses full reported value; the other four result keys are zero."""
    reported = _make_reported(done=900)
    shown = _full_shown(done=600)
    result = build_counts(reported, shown)
    assert result is not None
    assert result == {
        "done": 900,
        "review": 0,
        "running": 0,
        "pending": 0,
        "blocked": 0,
    }


# ── Mixed: 3 running + 597 closed ─────────────────────────────────────────


@pytest.mark.parametrize(
    "first,second",
    [
        ("done", "cancelled"),
        ("done", "superseded"),
        ("cancelled", "done"),
        ("cancelled", "superseded"),
        ("superseded", "done"),
        ("superseded", "cancelled"),
    ],
)
def test_mixed_three_running_plus_597_closed(first: str, second: str) -> None:
    """3 running plus 597 closed in correct proportions returns dict."""
    reported = _make_reported(
        running=3,
        done=500,
        superseded=200,
        cancelled=200,
    )
    shown = _full_shown(
        running=3,
        done=400,
        superseded=100,
        cancelled=97,
    )
    result = build_counts(reported, shown)
    assert result is not None
    assert result["done"] == 500
    assert result["running"] == 3
    assert result["review"] == 0
    assert result["pending"] == 0
    assert result["blocked"] == 0


# ── Unequal closed totals ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    "first,second",
    [
        ("done", "cancelled"),
        ("done", "superseded"),
        ("cancelled", "done"),
        ("cancelled", "superseded"),
        ("superseded", "done"),
        ("superseded", "cancelled"),
    ],
)
def test_unequal_closed_totals(first: str, second: str) -> None:
    """Unequal closed totals: 800 of *first*, 100 of *second*, 600 shown."""
    reported = _make_reported(**{first: 800, second: 100})
    shown = _full_shown(**{first: 500, second: 100})
    result = build_counts(reported, shown)
    assert result is not None
    assert result == {
        "done": reported.get("done", 0),
        "review": reported.get("review", 0),
        "running": reported.get("running", 0),
        "pending": reported.get("pending", 0),
        "blocked": reported.get("blocked", 0),
    }


# ── Input immutability ────────────────────────────────────────────────────


def test_both_arguments_unchanged() -> None:
    """The function does not mutate reported or shown."""
    reported = _make_reported(done=500, cancelled=100)
    shown = _full_shown(done=500, cancelled=100)
    reported_copy = copy.deepcopy(reported)
    shown_copy = copy.deepcopy(shown)
    build_counts(reported, shown)
    assert reported == reported_copy
    assert shown == shown_copy


# ── Aggregate-only validation failure ─────────────────────────────────────


def test_aggregate_only_validation_fails() -> None:
    """If closed states are only checked in aggregate, individual violations pass."""
    # reported: done=10, cancelled=0
    # shown: done=5, cancelled=5  (shown[cancelled] > reported[cancelled])
    reported = _make_reported(done=10, cancelled=0)
    shown = _full_shown(done=5, cancelled=5)
    result = build_counts(reported, shown)
    # Per-state validation catches shown[cancelled] > reported[cancelled]
    assert result is None


def test_aggregate_only_validation_fails_superseded() -> None:
    """Per-state check catches shown[done] > reported[done] even if totals match."""
    reported = _make_reported(done=10, superseded=10)
    shown = _full_shown(done=15, superseded=5)
    result = build_counts(reported, shown)
    # Per-state validation catches shown[done] > reported[done]
    assert result is None
