"""Verify queue export totals against reported aggregate counts.

Checks that the visible rows' state counts are consistent with the
already-decoded internal aggregate, without inferring hidden rows.
"""

from collections.abc import Mapping

_MAX_STATE = 2**31 - 1
_EXPORT_LIMIT = 600
_ALLOWED = ("running", "blocked", "review", "pending", "done", "superseded", "cancelled")
_PRIORITY = ("running", "blocked", "review", "pending")
_RESULT_KEYS = ("done", "review", "running", "pending", "blocked")


def _is_valid_count(val: object) -> bool:
    """Return True when val is a non-bool int in [0, 2**31-1]."""
    return isinstance(val, int) and not isinstance(val, bool) and 0 <= val <= _MAX_STATE


def build_counts(reported: object, shown: Mapping[str, int]) -> dict[str, int] | None:
    """Validate that shown counts are consistent with reported totals.

    Args:
        reported: The internal aggregate counts keyed by state name.
        shown: The validated state counts of the visible rows.

    Returns:
        A fresh dict with five keys (done, review, running, pending, blocked)
        and their full reported values, or None if invalid or inconsistent.
    """
    if not isinstance(reported, Mapping):
        return None

    for key in _ALLOWED:
        if not _is_valid_count(reported.get(key, 0)):
            return None

    for key, val in shown.items():
        if key not in _ALLOWED or not _is_valid_count(val):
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
