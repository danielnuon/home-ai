"""Verify that one measurement window covers the stated number of busy workers.

Provides :func:`busy_window` which checks whether a sequence of occupancy
samples proves that exactly *n* workers were busy throughout a time window.
"""

import math
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime


def busy_window(
    samples: Iterable[Mapping[str, object]],
    start: datetime,
    end: datetime,
    n: int,
    *,
    min_share: float = 1.0,
) -> bool:
    """Check that samples prove *n* workers were busy over ``[start, end)``.

    The function validates all arguments, converts times to UTC, and verifies
    that every sample has ``running == n`` (or allows a dip where the count is
    below n, i.e. any value from 0 to n-1), times are strictly increasing,
    gaps between consecutive samples (and between start/first and last/end)
    do not exceed 90 seconds, at least
    two samples exist, the first and last sample have ``running == n``, no two
    consecutive dips occur, and the share of full samples meets ``min_share``.

    Args:
        samples: Iterable of row dicts with ``time`` (ISO-aware datetime string)
            and ``running`` (integer) fields. Already filtered to ``[start, end)``.
        start: Aware datetime marking the window start (inclusive).
        end: Aware datetime marking the window end (exclusive).
        n: Expected number of busy workers; must be an int in 1..8.
        min_share: Minimum fraction of samples that must have ``running == n``.
            Must be a number in (0, 1]; defaults to 1.0.

    Returns:
        True if the samples prove exactly *n* workers were busy throughout
        the window; False otherwise. Invalid arguments (n not an int in 1..8,
        start or end not aware datetimes, start >= end, unparseable or
        naive sample times, bad sample structure, or gaps exceeding 90
        seconds) yield False without raising.
    """
    if not _valid_args(start, end, n):
        return False
    if not _valid_min_share(min_share):
        return False
    parsed = _collect_samples(samples, start, end, n)
    if parsed is None or len(parsed) < 2:
        return False
    running_counts = [r[1] for r in parsed]
    if not _check_dips(running_counts, n):
        return False
    if not _check_share(running_counts, n, min_share):
        return False
    return _check_gaps(parsed, start, end)


def _valid_args(start: datetime, end: datetime, n: int) -> bool:
    """Return True when all top-level arguments are acceptable."""
    if not isinstance(n, int) or isinstance(n, bool) or n < 1 or n > 8:
        return False
    if not isinstance(start, datetime) or not isinstance(end, datetime):
        return False
    if start.tzinfo is None or end.tzinfo is None:
        return False
    try:
        if start.utcoffset() is None or end.utcoffset() is None:
            return False
        start_utc = start.astimezone(UTC)
        end_utc = end.astimezone(UTC)
    except (OverflowError, ValueError, TypeError):
        return False
    return start_utc < end_utc


def _valid_min_share(min_share: float) -> bool:
    """Return True when min_share is a valid number in (0, 1]."""
    if isinstance(min_share, bool):
        return False
    if not isinstance(min_share, (int, float)):
        return False
    if min_share <= 0 or min_share > 1:
        return False
    return not (isinstance(min_share, float) and math.isnan(min_share))


def _try_parse(row: object, start: datetime, end: datetime, n: int) -> tuple[datetime, int] | None:
    """Try to parse one row; return (utc_time, running) or None."""
    if not isinstance(row, Mapping) or "time" not in row or "running" not in row:
        return None
    time_val = row["time"]
    running_val = row["running"]
    if (
        not isinstance(time_val, str)
        or not isinstance(running_val, int)
        or isinstance(running_val, bool)
    ):
        return None
    try:
        dt = datetime.fromisoformat(time_val)
        if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
            return None
        dt_utc = dt.astimezone(UTC)
    except (ValueError, TypeError, OverflowError):
        return None
    if not (start <= dt_utc < end and 0 <= running_val <= n):
        return None
    return (dt_utc, running_val)


def _collect_samples(
    samples: Iterable[Mapping[str, object]],
    start: datetime,
    end: datetime,
    n: int,
) -> list[tuple[datetime, int]] | None:
    """Parse and validate all samples, returning None on any error."""
    parsed: list[tuple[datetime, int]] = []
    for row in samples:
        result = _try_parse(row, start, end, n)
        if result is None:
            return None
        parsed.append(result)
    return parsed


def _check_dips(running_counts: list[int], n: int) -> bool:
    """Return True when dip rules are satisfied for the running counts."""
    if running_counts[0] != n or running_counts[-1] != n:
        return False
    for i in range(1, len(running_counts)):
        if running_counts[i] < n and running_counts[i - 1] < n:
            return False
    return True


def _check_share(running_counts: list[int], n: int, min_share: float) -> bool:
    """Return True when the share of full samples meets min_share."""
    full = sum(1 for r in running_counts if r == n)
    total = len(running_counts)
    return not (full < min_share * total)


def _check_gaps(parsed: list[tuple[datetime, int]], start: datetime, end: datetime) -> bool:
    """Verify strictly increasing order and all gaps <= 90 seconds."""
    for i in range(1, len(parsed)):
        if parsed[i][0] <= parsed[i - 1][0]:
            return False
    gap_start_first = (parsed[0][0] - start).total_seconds()
    if gap_start_first > 90 or gap_start_first < 0:
        return False
    for i in range(1, len(parsed)):
        gap = (parsed[i][0] - parsed[i - 1][0]).total_seconds()
        if gap > 90:
            return False
    gap_last_end = (end - parsed[-1][0]).total_seconds()
    return not (gap_last_end > 90 or gap_last_end < 0)
