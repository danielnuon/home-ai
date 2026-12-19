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
        - ``reference`` (int): count of rows where both ``all_specs_valid``
          and ``reference_first_pass`` are True.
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
    """Convert a timezone-aware datetime to UTC.

    Args:
        dt: A timezone-aware datetime.

    Returns:
        The same instant expressed in UTC.

    Raises:
        ValueError: If *dt* is naive (no timezone info).
    """
    if dt.tzinfo is None:
        raise ValueError("All datetimes must be timezone-aware")
    return dt.astimezone(UTC)


def _sessions_overlap(
    s1: tuple[datetime, datetime],
    s2: tuple[datetime, datetime],
    window_start: datetime,
    window_end: datetime,
) -> bool:
    """Check if two sessions overlap within a window.

    Zero-length sessions do not overlap.  Sessions entirely outside
    the window do not overlap.

    Args:
        s1: First session (start, end) in UTC.
        s2: Second session (start, end) in UTC.
        window_start: Window start (UTC).
        window_end: Window end (UTC).

    Returns:
        True if the two sessions overlap within the window.
    """
    s1_start, s1_end = s1
    s2_start, s2_end = s2
    if s1_start == s1_end or s2_start == s2_end:
        return False
    if not (s1_start < window_end and s1_end > window_start):
        return False
    if not (s2_start < window_end and s2_end > window_start):
        return False
    return s1_start < s2_end and s2_start < s1_end


def _count_qualifying_requests(
    requests: Mapping[str, tuple[datetime, datetime, datetime, datetime, bool]],
    window_start: datetime,
    window_end: datetime,
) -> int:
    """Count requests that qualify within the window.

    A qualifying request has a nonblank id, complete_log=True, and
    satisfies start <= requested <= merged <= installed <= validated < end.

    Args:
        requests: Mapping of request id to lifecycle timestamps.
        window_start: Window start (UTC).
        window_end: Window end (UTC).

    Returns:
        Count of qualifying requests.
    """
    qualifying = 0
    for req_id, (requested, merged, installed, validated, complete_log) in requests.items():
        if not isinstance(req_id, str) or req_id.strip() == "":
            continue
        if not complete_log:
            continue
        req_utc = _to_utc(requested)
        merged_utc = _to_utc(merged)
        installed_utc = _to_utc(installed)
        validated_utc = _to_utc(validated)
        if window_start <= req_utc <= merged_utc <= installed_utc <= validated_utc < window_end:
            qualifying += 1
    return qualifying


def autonomy_window(
    start: datetime,
    end: datetime,
    sessions: Iterable[tuple[datetime, datetime]],
    requests: Mapping[str, tuple[datetime, datetime, datetime, datetime, bool]],
) -> bool:
    """Check a 72-hour window for five validated requests.

    Validates that *start* and *end* form a 72-hour half-open window
    ``[start, end)``, that no two sessions overlap within the window,
    and that at least five nonblank request ids satisfy the full
    lifecycle ordering with ``complete_log`` set.

    Args:
        start: Window start (inclusive). Must be timezone-aware.
        end: Window end (exclusive). Must be timezone-aware.
        sessions: Iterable of ``(session_start, session_end)`` pairs.
            A reversed session (start > end) raises ValueError.
            Zero-length sessions (start == end) do not overlap.
        requests: Mapping of request id to
            ``(requested, merged, installed, validated, complete_log)``.

    Returns:
        True when the window is valid, sessions do not overlap, and
        at least five qualifying requests exist.

    Raises:
        ValueError: If any datetime is naive, a session is reversed,
            sessions overlap within the window, the window is not
            exactly 72 hours, or fewer than five qualifying requests.
    """
    start_utc = _to_utc(start)
    end_utc = _to_utc(end)

    if end_utc - start_utc != timedelta(hours=72):
        raise ValueError("Window must be exactly 72 hours")

    # Validate sessions: check for reversed sessions and overlaps
    session_list: list[tuple[datetime, datetime]] = []
    for sess in sessions:
        sess_start = _to_utc(sess[0])
        sess_end = _to_utc(sess[1])
        if sess_start > sess_end:
            raise ValueError("Reversed session is invalid")
        session_list.append((sess_start, sess_end))

    # Check for overlapping sessions within the window
    for i in range(len(session_list)):
        for j in range(i + 1, len(session_list)):
            if _sessions_overlap(session_list[i], session_list[j], start_utc, end_utc):
                raise ValueError("Sessions overlap within the window")

    # Validate requests: at least 5 nonblank ids with full lifecycle
    qualifying = _count_qualifying_requests(requests, start_utc, end_utc)

    if qualifying < 5:
        raise ValueError(f"Need at least 5 qualifying requests, got {qualifying}")

    return True
