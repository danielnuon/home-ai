"""Two-week feedback summary for Atlas suggestions (spec v2 section 15.6)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any


@dataclass(frozen=True)
class FeedbackDay:
    """One day of suggestion activity."""

    day: date
    shown: int
    approved: int
    dismissed: int
    undone: int


@dataclass(frozen=True)
class Feedback:
    """Aggregated two-week feedback summary."""

    shown: int
    approved: int
    dismissed: int
    undone: int
    slow: bool


def _is_plain_date(d: Any) -> bool:
    """Return True when *d* is a plain date, not a datetime."""
    return isinstance(d, date) and not isinstance(d, datetime)


def _validate_count(value: Any) -> bool:
    """Return True when *value* is a plain int, not a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_entry(fd: FeedbackDay) -> bool:
    """Return True when all counts are valid non-negative ints."""
    for field_name in ("shown", "approved", "dismissed", "undone"):
        if not _validate_count(getattr(fd, field_name)):
            return False
    if fd.shown < 0 or fd.approved < 0 or fd.dismissed < 0 or fd.undone < 0:
        return False
    if fd.approved + fd.dismissed > fd.shown:
        return False
    return fd.undone <= fd.approved


def _build_window(today: date) -> tuple[date, date, set[date]] | None:
    """Build the 14-day window and return (start, end, required_dates)."""
    if not _is_plain_date(today):
        return None
    try:
        yesterday = today - timedelta(days=1)
        window_start = yesterday - timedelta(days=13)
    except (OverflowError, ValueError):
        return None
    required_dates: set[date] = set()
    current = window_start
    for _ in range(14):
        required_dates.add(current)
        try:
            current = current + timedelta(days=1)
        except (OverflowError, ValueError):
            return None
    return window_start, yesterday, required_dates


def feedback(days: Iterable[FeedbackDay], today: date) -> Feedback | None:
    """Aggregate exactly two weeks of suggestion feedback.

    Args:
        days: One-shot iterable of FeedbackDay records.
        today: The current local calendar date.

    Returns:
        A Feedback instance with exact sums and the slow flag, or None when
        the input is invalid.

    Raises:
        ValueError: When *today* is not a valid date or the 14 prior dates
            cannot be represented.
    """
    window = _build_window(today)
    if window is None:
        return None

    window_start, yesterday, required_dates = window

    seen: dict[date, FeedbackDay] = {}
    for day_entry in days:
        d = day_entry.day
        if not _is_plain_date(d):
            return None
        if d < window_start or d > yesterday:
            continue
        if d in seen:
            return None
        seen[d] = day_entry

    if seen.keys() != required_dates:
        return None

    for fd in seen.values():
        if not _validate_entry(fd):
            return None

    total_shown = sum(fd.shown for fd in seen.values())
    total_approved = sum(fd.approved for fd in seen.values())
    total_dismissed = sum(fd.dismissed for fd in seen.values())
    total_undone = sum(fd.undone for fd in seen.values())

    slow = total_shown > 0 and total_approved * 5 < total_shown

    return Feedback(
        shown=total_shown,
        approved=total_approved,
        dismissed=total_dismissed,
        undone=total_undone,
        slow=slow,
    )


def suggestion_times(
    report: Feedback | None, *, paused: bool, stopped: bool, reduced: bool
) -> tuple[tuple[int, int], ...]:
    """Return the allowed automatic local clock slots.

    Args:
        report: Aggregated feedback summary, or None when no data is available.
        paused: True when Atlas suggestions are paused by the Owner.
        stopped: True when the kill switch has stopped all suggestions.
        reduced: True when a previous low-approval decision is in effect.

    Returns:
        A tuple of (hour, minute) pairs representing the allowed automatic
        suggestion times. Empty when stopped or paused. One slot ((6, 0),)
        when reduced or the report is slow. Three slots otherwise.
    """
    if stopped or paused:
        return ()
    if reduced or (report is not None and report.slow):
        return ((6, 0),)
    return ((6, 0), (12, 30), (17, 30))
