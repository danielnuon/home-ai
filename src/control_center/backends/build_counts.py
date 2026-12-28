"""Verify queue export totals against reported aggregate counts.

Checks that the visible rows' state counts are consistent with the
already-decoded internal aggregate, without inferring hidden rows.
"""

from collections.abc import Mapping
from typing import cast

_MAX_STATE = 2**31 - 1
_EXPORT_LIMIT = 600
_ALLOWED = ("running", "blocked", "review", "pending", "done", "superseded", "cancelled")
_PRIORITY = ("running", "blocked", "review", "pending")
_RESULT_KEYS = ("done", "review", "running", "pending", "blocked")
_CLOSED_STATES = ("done", "superseded", "cancelled")


def _is_valid_count(val: object) -> bool:
    """Return True when val is a non-bool int in [0, 2**31-1]."""
    return isinstance(val, int) and not isinstance(val, bool) and 0 <= val <= _MAX_STATE


def _validate_mapping(mapping: Mapping[str, object]) -> bool:
    """Return True when all keys are allowed and all values are valid counts."""
    return all(key in _ALLOWED for key in mapping) and all(
        _is_valid_count(val) for val in mapping.values()
    )


def _validate_closed_states(reported: Mapping[str, object], shown: Mapping[str, object]) -> bool:
    """Return True when shown <= reported for closed states."""
    for state in _CLOSED_STATES:
        s_val = cast(int, shown.get(state, 0))
        r_val = cast(int, reported.get(state, 0))
        if s_val > r_val:
            return False
    return True


def _validate_all(reported: Mapping[str, object], shown: Mapping[str, object]) -> bool:
    """Run all validation checks on reported and shown mappings."""
    return (
        _validate_mapping(reported)
        and _validate_mapping(shown)
        and _validate_closed_states(reported, shown)
    )


def build_counts(reported: object, shown: object) -> dict[str, int] | None:
    """Validate that shown counts are consistent with reported totals.

    Args:
        reported: The internal aggregate counts keyed by state name.
        shown: The validated state counts of the visible rows.

    Returns:
        A fresh dict with five keys (done, review, running, pending, blocked)
        and their full reported values, or None if invalid or inconsistent.
    """
    if not isinstance(reported, Mapping) or not isinstance(shown, Mapping):
        return None

    if not _validate_all(reported, shown):
        return None

    total_reported = sum(reported.get(s, 0) for s in _ALLOWED)
    total_shown = sum(shown.get(s, 0) for s in _ALLOWED)
    expected_shown = min(_EXPORT_LIMIT, total_reported)

    if total_shown != expected_shown:
        return None

    remaining = expected_shown
    for state in _PRIORITY:
        reported_val = reported.get(state, 0)
        visible_val = shown.get(state, 0)
        expected = min(reported_val, remaining)
        if visible_val != expected:
            return None
        remaining -= expected

    return {key: reported.get(key, 0) for key in _RESULT_KEYS}
