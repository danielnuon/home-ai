"""Check that local-code attempts are safely covered exactly once.

Given attempts already filtered into a measurement interval, return True only when
at least one local code completion exists and every such completion is covered
exactly once without overlap with a different slot count.
"""

import math
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import cast


def _is_completion(row: Mapping[str, object]) -> bool:
    """Return True when lane, job, and result match a local code completion."""
    return (
        row.get("lane") == "local"
        and row.get("job") == "code"
        and row.get("result") in ("review", "failed")
    )


def _validate_id(attempt: object) -> bool:
    """Return True when attempt is a plain positive integer."""
    if isinstance(attempt, bool):
        return False
    return isinstance(attempt, int) and attempt >= 1


def _validate_wall_s(wall_s: object) -> bool:
    """Return True when wall_s is a finite positive number."""
    if isinstance(wall_s, bool):
        return False
    if not isinstance(wall_s, (int, float)):
        return False
    try:
        return wall_s > 0 and math.isfinite(wall_s)
    except (OverflowError, ValueError):
        return False


def _to_utc(dt: datetime) -> datetime:
    """Convert an aware datetime to UTC, raising ValueError on overflow."""
    try:
        return dt.astimezone(UTC)
    except (OverflowError, ValueError, TypeError) as exc:
        raise ValueError from exc


def _parse_time(time_str: object, stable_since: datetime, wall_s: float) -> bool:
    """Parse and validate an ISO time string against stable_since and wall_s.

    Returns True when the time is a valid aware datetime whose UTC-converted
    elapsed seconds from stable_since are at least wall_s + 1.
    """
    if not isinstance(time_str, str):
        return False
    try:
        _tz = stable_since.tzinfo
        if _tz is None:
            return False
        if stable_since.utcoffset() is None:
            return False
        parsed = datetime.fromisoformat(time_str)
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            return False
        utc_time = _to_utc(parsed)
        utc_stable = _to_utc(stable_since)
        elapsed = (utc_time - utc_stable).total_seconds()
    except (OverflowError, TypeError, ValueError):
        return False
    return elapsed >= wall_s + 1


def _validate_completion(row: Mapping[str, object], stable_since: datetime) -> bool:
    """Return True when a completion row passes all field validations."""
    completion_id = row.get("id")
    if not isinstance(completion_id, str) or not completion_id.strip():
        return False
    attempt = row.get("attempt")
    if not _validate_id(attempt):
        return False
    wall_s = row.get("wall_s")
    if not _validate_wall_s(wall_s):
        return False
    time_str = row.get("time")
    if time_str is None:
        return False
    return _parse_time(time_str, stable_since, cast(float, wall_s))


def covers_attempts(rows: Iterable[Mapping[str, object]], stable_since: datetime) -> bool:
    """Return True when local-code completions are safely covered exactly once.

    A local code completion is a row with lane "local", job "code", and
    result "review" or "failed". Each must have a nonblank string id, a
    plain positive integer attempt, an aware ISO time string, and a finite
    positive wall_s (never bool). The elapsed seconds between stable_since
    and the UTC-converted time must be at least wall_s + 1. Duplicate
    (id, attempt) pairs are rejected. Non-mapping rows are rejected.
    Returns False on any malformed data.

    Args:
        rows: Attempts already filtered by finish time into a measurement interval.
        stable_since: UTC instant when the count was verified stable.

    Returns:
        True only if at least one local code completion exists and every
        such completion is safely covered exactly once.
    """
    if not isinstance(stable_since, datetime):
        return False

    seen: set[tuple[str, int]] = set()
    has_completion = False

    for row in rows:
        if not isinstance(row, Mapping):
            return False

        if not _is_completion(row):
            continue

        if not _validate_completion(row, stable_since):
            return False

        id_val = row["id"]
        attempt_val = row["attempt"]
        assert isinstance(id_val, str)
        assert isinstance(attempt_val, int)
        key = (id_val, attempt_val)
        if key in seen:
            return False
        seen.add(key)
        has_completion = True

    return has_completion
