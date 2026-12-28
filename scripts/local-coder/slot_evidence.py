"""Evaluate first-word timing evidence for a concurrency trial.

This module provides a single offline function that inspects decoded
interactive-measurement rows and returns a status based on the
``first_word_ms`` field.
"""

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from math import isfinite
from typing import TypeGuard

_UTC = UTC


def _is_valid_number(value: object) -> TypeGuard[int | float]:
    """Return True if *value* is a non-bool numeric that is non-negative."""
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float)):
        return False
    if isinstance(value, float) and not isfinite(value):
        return False
    return not value < 0


def chat_signal(rows: Iterable[Mapping[str, object]]) -> str:
    """Return a status string from *rows* based on ``first_word_ms`` values.

    Args:
        rows: An iterable of mappings, each representing one already-decoded
            interactive measurement in the trial window.

    Returns:
        ``'slow'`` if any *first_word_ms* exceeds 3000 (exactly 3000 passes).
        ``'unknown'`` if there are no rows, any *first_word_ms* is missing,
        ``None``, a ``bool``, negative, non-finite, or a non-number, or if a
        row is not a mapping.  ``'ok'`` otherwise.
    """
    slow = False
    unknown = False
    saw_row = False

    for row in rows:
        if not isinstance(row, Mapping):
            unknown = True
            continue
        saw_row = True
        value = row.get("first_word_ms")
        if value is None or not _is_valid_number(value):
            unknown = True
        elif value > 3000:
            slow = True

    if slow:
        return "slow"
    if not saw_row or unknown:
        return "unknown"
    return "ok"


def _check_pressure(samples: list[Mapping[str, object]]) -> bool:
    """Return True if any sample has pressure_level 2 or 4."""
    for row in samples:
        if not isinstance(row, Mapping):
            continue
        pl = row.get("pressure_level")
        if isinstance(pl, int) and not isinstance(pl, bool) and pl in (2, 4):
            return True
    return False


def _check_kill(attempts: list[Mapping[str, object]]) -> bool:
    """Return True if any attempt has positive oom_kills or exit_137."""
    for row in attempts:
        if not isinstance(row, Mapping):
            continue
        ok = row.get("oom_kills")
        ex = row.get("exit_137")
        if isinstance(ok, int) and not isinstance(ok, bool) and ok > 0:
            return True
        if isinstance(ex, int) and not isinstance(ex, bool) and ex > 0:
            return True
    return False


def _validate_samples(
    samples: list[Mapping[str, object]],
) -> tuple[list[Mapping[str, object]], bool]:
    """Validate samples; return (valid_list, has_invalid)."""
    result: list[Mapping[str, object]] = []
    has_invalid = False
    for row in samples:
        if not isinstance(row, Mapping):
            has_invalid = True
            continue
        pl = row.get("pressure_level")
        if not isinstance(pl, int) or isinstance(pl, bool) or pl not in (1, 2, 4):
            has_invalid = True
            continue
        su = row.get("swap_used_mb")
        if su is None or not _is_valid_number(su):
            has_invalid = True
            continue
        result.append(row)
    return result, has_invalid


def _validate_attempts(
    attempts: list[Mapping[str, object]],
) -> list[Mapping[str, object]] | None:
    """Validate attempts; return list or None if any row is invalid."""
    result: list[Mapping[str, object]] = []
    for row in attempts:
        if not isinstance(row, Mapping):
            return None
        ok = row.get("oom_kills")
        if not isinstance(ok, int) or isinstance(ok, bool) or ok < 0:
            return None
        ex = row.get("exit_137")
        if not isinstance(ex, int) or isinstance(ex, bool) or ex < 0:
            return None
        result.append(row)
    return result if len(result) > 0 else None


def _check_attempts(
    attempts: list[Mapping[str, object]],
) -> tuple[bool, bool]:
    """Return (has_kill, has_invalid) for *attempts*.

    A kill is detected when any attempt has a positive oom_kills or
    exit_137.  Invalid rows are flagged but do not produce a kill.
    """
    has_kill = False
    has_invalid = False
    for row in attempts:
        if not isinstance(row, Mapping):
            has_invalid = True
            continue
        ok = row.get("oom_kills")
        ex = row.get("exit_137")
        if (isinstance(ok, int) and not isinstance(ok, bool) and ok > 0) or (
            isinstance(ex, int) and not isinstance(ex, bool) and ex > 0
        ):
            has_kill = True
        elif (
            not isinstance(ok, int)
            or isinstance(ok, bool)
            or ok < 0
            or not isinstance(ex, int)
            or isinstance(ex, bool)
            or ex < 0
        ):
            has_invalid = True
    return has_kill, has_invalid


def memory_signal(
    samples: Iterable[Mapping[str, object]], attempts: Iterable[Mapping[str, object]]
) -> str:
    """Return a memory-trial status from *samples* and *attempts*.

    Reads ``pressure_level`` (1=normal, 2=warning, 4=critical),
    ``swap_used_mb`` (finite non-negative int/float, not bool) from samples,
    and ``oom_kills`` / ``exit_137`` (plain non-negative ints) from attempts.

    Known alarms take precedence over unknowns, regardless of row order.

    Args:
        samples: An iterable of mappings, each representing one occupancy
            sample in chronological order within the trial window.
        attempts: An iterable of mappings, each representing one attempt
            record within the trial window.

    Returns:
        ``'pressure'`` if any sample has pressure_level 2 or 4.
        ``'kill'`` if any attempt has a positive oom_kills or exit_137.
        ``'swap'`` if any valid swap_used_mb exceeds the preceding valid
            swap sample (even after a decrease).
        ``'unknown'`` if fewer than two valid samples, no attempts, any
            missing/invalid field or malformed row.
        ``'ok'`` otherwise.
    """
    sample_list = list(samples)
    attempt_list = list(attempts)

    if _check_pressure(sample_list):
        return "pressure"

    if not attempt_list:
        return "unknown"

    has_kill, has_invalid_attempt = _check_attempts(attempt_list)
    if has_kill:
        return "kill"

    valid_samples, has_invalid_sample = _validate_samples(sample_list)

    if len(valid_samples) < 2:
        return "unknown"

    prev_swap: int | float | None = None
    for row in valid_samples:
        su_val = row["swap_used_mb"]
        assert _is_valid_number(su_val)
        if prev_swap is not None and su_val > prev_swap:
            return "swap"
        prev_swap = su_val

    return "ok" if not has_invalid_sample and not has_invalid_attempt else "unknown"


def _to_utc(dt: datetime) -> datetime:
    """Convert *dt* to UTC, raising ``ValueError`` on conversion failure."""
    try:
        return dt.astimezone(_UTC)
    except (OverflowError, ValueError, TypeError):
        raise ValueError(f"cannot convert {dt!r} to UTC") from None


def _validate_bounds(start: datetime, end: datetime) -> tuple[datetime, datetime]:
    """Validate and convert bounds to UTC, raising on invalid input.

    Checks that both bounds have timezone info with non-None utcoffset,
    converts them to UTC, and verifies start < end.
    """
    try:
        start_offset = start.utcoffset()
    except (OverflowError, TypeError, ValueError, AttributeError):
        raise ValueError("start must be timezone-aware with a valid offset") from None
    if start_offset is None:
        raise ValueError("start must be timezone-aware with a valid offset")
    try:
        end_offset = end.utcoffset()
    except (OverflowError, TypeError, ValueError, AttributeError):
        raise ValueError("end must be timezone-aware with a valid offset") from None
    if end_offset is None:
        raise ValueError("end must be timezone-aware with a valid offset")
    start_utc = _to_utc(start)
    end_utc = _to_utc(end)
    if start_utc >= end_utc:
        raise ValueError("start must be earlier than end")
    return start_utc, end_utc


def in_window(
    rows: Iterable[Mapping[str, object]],
    start: datetime,
    end: datetime,
) -> list[Mapping[str, object]]:
    """Return rows whose ``time`` key falls in [start, end).

    The ``time`` value must be a string parsable by *datetime.fromisoformat*
    with an explicit UTC offset.  Comparison is done in UTC.  Rows with
    missing, naive or unconvertible timestamps are silently dropped.

    Args:
        rows: An iterable of mappings, each containing a ``time`` string key.
        start: Inclusive lower bound; must be timezone-aware and earlier than
            *end*.
        end: Exclusive upper bound; must be timezone-aware.

    Returns:
        A new list of rows whose ``time`` falls in [start, end), preserving
        input order and duplicates.

    Raises:
        ValueError: If *start* or *end* is naive, or *start* is not earlier
            than *end*, or bounds cannot be converted to UTC.
    """
    start_utc, end_utc = _validate_bounds(start, end)

    result: list[Mapping[str, object]] = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        ts_raw = row.get("time")
        if not isinstance(ts_raw, str):
            continue
        try:
            ts = datetime.fromisoformat(ts_raw)
        except (ValueError, TypeError):
            continue
        if ts.tzinfo is None:
            continue
        try:
            ts_utc = _to_utc(ts)
        except ValueError:
            continue
        if start_utc <= ts_utc < end_utc:
            result.append(row)
    return result
