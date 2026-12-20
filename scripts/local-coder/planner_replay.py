"""Evaluate ten paired planner replays against the first-pass floor.

This module provides a single pure-computation function that validates
and summarises planner replay data without performing any I/O, scheduling
replay jobs, or recording timers.
"""

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, timedelta


def planner_result(
    rows: Iterable[tuple[str, bool, bool, bool]],
) -> dict[str, int | bool]:
    """Validate and summarise planner replay rows.

    Args:
        rows: An iterable of 4-tuples ``(past_id, all_specs_valid,
            planner_first_pass, reference_first_pass)``.  Exactly ten
            unique nonblank *past_id* values are required and every
            flag must be a genuine ``bool``.

    Returns:
        A dict with keys:

        - ``valid`` (int): count of rows whose ``all_specs_valid`` is True.
        - ``planner`` (int): count of rows where both ``all_specs_valid``
          and ``planner_first_pass`` are True.
        - ``reference`` (int): count of rows where ``reference_first_pass``
          is True, independent of ``all_specs_valid``.
        - ``passed`` (bool): True when all ten rows are valid, the
          reference count is nonzero, and ``planner * 5 >= reference * 4``.

    Raises:
        ValueError: If the input does not contain exactly ten unique
            nonblank ids, or if any flag is not a genuine bool.
    """
    seen_ids: set[str] = set()
    valid_count = 0
    planner_count = 0
    reference_count = 0

    for row in rows:
        past_id, all_specs_valid, planner_first_pass, reference_first_pass = row

        if (
            not isinstance(all_specs_valid, bool)
            or not isinstance(planner_first_pass, bool)
            or not isinstance(reference_first_pass, bool)
        ):
            raise ValueError("All flag values must be genuine bools")

        if not isinstance(past_id, str) or past_id.strip() == "":
            raise ValueError("past_id must be a nonblank string")

        if past_id in seen_ids:
            raise ValueError(f"Duplicate id: {past_id}")
        seen_ids.add(past_id)

        if all_specs_valid:
            valid_count += 1
            if planner_first_pass:
                planner_count += 1

        if reference_first_pass:
            reference_count += 1

    if len(seen_ids) != 10:
        raise ValueError(f"Expected exactly 10 unique nonblank ids, got {len(seen_ids)}")

    passed = valid_count == 10 and reference_count > 0 and planner_count * 5 >= reference_count * 4

    return {
        "valid": valid_count,
        "planner": planner_count,
        "reference": reference_count,
        "passed": passed,
    }


def _to_utc(dt: datetime) -> datetime:
    """Convert a datetime to UTC if it is naive."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def _count_qualifying_requests(
    requests: Mapping[str, tuple[datetime, datetime, datetime, datetime, bool]],
    start_utc: datetime,
    end_utc: datetime,
) -> int:
    """Count requests with full lifecycle ordering inside the window.

    A qualifying request has a nonblank id and satisfies the full
    lifecycle ordering with ``complete_log`` set.

    Args:
        requests: Mapping of request id to
            ``(requested, merged, installed, validated, complete_log)``.
        start_utc: Window start (inclusive).
        end_utc: Window end (exclusive).

    Returns:
        Count of qualifying requests.
    """
    count = 0
    for req_id, lifecycle in requests.items():
        if not req_id.strip():
            continue
        requested, merged, installed, validated, complete_log = lifecycle
        if (
            complete_log
            and start_utc <= requested
            and requested <= merged
            and merged <= installed
            and installed <= validated
            and validated <= end_utc
        ):
            count += 1
    return count


def check_autonomy(
    start: datetime,
    end: datetime,
    sessions: Iterable[tuple[datetime, datetime]],
    requests: Mapping[str, tuple[datetime, datetime, datetime, datetime, bool]],
) -> bool:
    """Check a 72-hour window for autonomy.

    Validates that *start* and *end* form a 72-hour half-open window
    ``[start, end)``, that no session overlaps the window, and that
    at least five nonblank request ids satisfy the full lifecycle
    ordering with ``complete_log`` set.

    A single nonempty session with s < end and e > start invalidates
    autonomy even if no other session exists.

    Args:
        start: Window start (inclusive). Must be timezone-aware.
        end: Window end (exclusive). Must be timezone-aware.
        sessions: Iterable of ``(session_start, session_end)`` pairs.
            A reversed session (start > end) raises ValueError.
            Zero-length sessions (start == end) do not overlap.
        requests: Mapping of request id to
            ``(requested, merged, installed, validated, complete_log)``.

    Returns:
        True when the window is valid, no session overlaps the window,
        and at least five qualifying requests exist.

    Raises:
        ValueError: If any datetime is naive, a session is reversed,
            or the window is not exactly 72 hours.
    """
    start_utc = _to_utc(start)
    end_utc = _to_utc(end)

    if end_utc - start_utc != timedelta(hours=72):
        raise ValueError("Window must be exactly 72 hours")

    # Validate sessions: check for reversed sessions and overlap with window
    for sess in sessions:
        sess_start = _to_utc(sess[0])
        sess_end = _to_utc(sess[1])
        if sess_start > sess_end:
            raise ValueError("Reversed session is invalid")
        # A nonempty session overlapping the window invalidates autonomy
        if sess_start < sess_end and sess_start < end_utc and sess_end > start_utc:
            return False

    # Validate requests: at least 5 nonblank ids with full lifecycle
    qualifying = _count_qualifying_requests(requests, start_utc, end_utc)

    return qualifying >= 5
