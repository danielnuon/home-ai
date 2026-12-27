"""Measure decode throughput per completed local coding attempt."""

import math
from collections.abc import Iterable, Mapping
from statistics import median


def _valid_counts(row: Mapping[str, object]) -> tuple[int, int] | None:
    """Return (tokens_out, decode_ms) if both are valid ints in range, else None."""
    tokens_out = row.get("tokens_out")
    decode_ms = row.get("decode_ms")
    if isinstance(tokens_out, bool) or not isinstance(tokens_out, int):
        return None
    if isinstance(decode_ms, bool) or not isinstance(decode_ms, int):
        return None
    max_i64 = 2**63 - 1
    if tokens_out < 0 or tokens_out > max_i64:
        return None
    if decode_ms < 1 or decode_ms > max_i64:
        return None
    return (tokens_out, decode_ms)


def _valid_timing(row: Mapping[str, object]) -> float | None:
    """Return throughput if row has valid timing, else None."""
    counts = _valid_counts(row)
    if counts is None:
        return None
    tokens_out, decode_ms = counts
    return tokens_out * 1000 / decode_ms


def stream_rates(
    rows: Iterable[Mapping[str, object]],
) -> tuple[int, int, float | None]:
    """Measure decode throughput for completed local coding attempts.

    Counts completed local coding attempts (job == 'code', lane == 'local',
    result 'review' or 'failed'). For each with plain integer tokens_out >= 0
    and plain integer decode_ms > 0 (never bool), computes tokens_out * 1000
    / decode_ms. Refuses inputs exceeding signed 64-bit as missing counts.

    Args:
        rows: Iterable of row mappings from the trial window.

    Returns:
        A tuple of (completed, measured, median_tps) where completed is the
        total number of completed local coding attempts, measured is the
        number with valid timing data, and median_tps is the median tokens
        per second or None if no valid timings exist.
    """
    completed = 0
    rates: list[float] = []

    for row in rows:
        if not isinstance(row, Mapping):
            continue
        if row.get("job") != "code":
            continue
        if row.get("lane") != "local":
            continue
        if row.get("result") not in ("review", "failed"):
            continue
        completed += 1
        rate = _valid_timing(row)
        if rate is not None:
            rates.append(rate)

    if rates:
        return (completed, len(rates), median(rates))
    return (completed, 0, None)


def _process_row(row: Mapping[str, object]) -> tuple[int, int, int, int] | None:
    """Process one row, returning counters or None if not a completed local job."""
    if row.get("job") != "code":
        return None
    if row.get("lane") != "local":
        return None
    result = row.get("result")
    if result not in ("review", "failed"):
        return None
    completed = 1
    accepted = 1 if result == "review" else 0
    first = 0
    first_accepted = 0
    attempt = row.get("attempt")
    if isinstance(attempt, int) and not isinstance(attempt, bool) and attempt == 1:
        first = 1
        first_accepted = accepted
    return (completed, accepted, first, first_accepted)


def work_rates(
    rows: Iterable[Mapping[str, object]],
    wall_seconds: float,
) -> tuple[int, int, int, float, float | None]:
    """Count accepted jobs per hour and first attempt quality.

    Given an already filtered time window with one row per attempt as emitted
    by the queue, returns (completed, accepted, first_attempts,
    accepted_per_hour, first_pass_fraction). Counts local code jobs with
    result 'review' or 'failed' only. A review result is accepted. First
    means attempt is a plain int exactly 1. Accepted per hour counts all
    completed attempts reaching review divided by actual elapsed
    wall_seconds / 3600, never adding durations of overlapping agents. The
    fraction is first attempts reaching review divided by first_attempts or
    None if zero first attempts.

    Args:
        rows: Iterable of row mappings from the trial window.
        wall_seconds: Actual elapsed wall time in seconds.

    Returns:
        A tuple of (completed, accepted, first_attempts, accepted_per_hour,
        first_pass_fraction).

    Raises:
        ValueError: If wall_seconds is nonpositive, nonnumeric, bool,
            unrepresentable, or produces a nonfinite rate.
    """
    if isinstance(wall_seconds, bool):
        raise ValueError("wall_seconds must not be a bool")
    if not isinstance(wall_seconds, (int, float)):
        raise ValueError("wall_seconds must be numeric")
    try:
        if not math.isfinite(wall_seconds):
            raise ValueError("wall_seconds must be finite")
    except OverflowError:
        raise ValueError("wall_seconds must be finite") from None
    if wall_seconds <= 0:
        raise ValueError("wall_seconds must be positive")

    completed = 0
    accepted = 0
    first_attempts = 0
    first_accepted = 0

    for row in rows:
        if not isinstance(row, Mapping):
            continue
        counters = _process_row(row)
        if counters is None:
            continue
        completed += counters[0]
        accepted += counters[1]
        first_attempts += counters[2]
        first_accepted += counters[3]

    accepted_per_hour = accepted * 3600 / wall_seconds
    if not math.isfinite(accepted_per_hour):
        raise ValueError("accepted_per_hour must be finite")
    first_pass_fraction = None if first_attempts == 0 else first_accepted / first_attempts

    return (completed, accepted, first_attempts, accepted_per_hour, first_pass_fraction)


def _aggregate_row_valid(row: Mapping[str, object], n: int) -> tuple[int, int, int] | None:
    """Validate a completed row and return (tokens_out, decode_ms, max_streams) or None."""
    counts = _valid_counts(row)
    if counts is None:
        return None
    tokens_out, decode_ms = counts
    max_streams = row.get("max_streams")
    if isinstance(max_streams, bool) or not isinstance(max_streams, int):
        return None
    if not (1 <= max_streams <= n):
        return None
    return (tokens_out, decode_ms, max_streams)


def aggregate_rate(rows: Iterable[Mapping[str, object]], n: int) -> float | None:
    """Estimate combined decode throughput under saturation of n workers.

    Uses the same filters as stream_rates (job == 'code', lane == 'local',
    result 'review' or 'failed'). Requires every completed row to have valid
    non-negative integer tokens_out, positive integer decode_ms (not bool,
    bounded by signed 64-bit), and a plain integer max_streams in 1..n.
    Returns None if any completed row is invalid, if there are no qualifying
    rows, or if no attempt reached n streams. Computes n * 1000 *
    SUM(tokens_out) / SUM(decode_ms) over all completed rows.

    Args:
        rows: Iterable of row mappings from the trial window.
        n: The number of simultaneous workers to verify saturation against.

    Returns:
        The combined decode throughput in tokens per second, or None.

    Raises:
        ValueError: If n is not a plain int in 1..8.
    """
    if isinstance(n, bool) or not isinstance(n, int) or n < 1 or n > 8:
        raise ValueError("n must be a plain int in 1..8")

    completed = 0
    total_tokens = 0
    total_decode_ms = 0
    reached_n = False

    for row in rows:
        if not isinstance(row, Mapping):
            continue
        if row.get("job") != "code":
            continue
        if row.get("lane") != "local":
            continue
        if row.get("result") not in ("review", "failed"):
            continue
        validated = _aggregate_row_valid(row, n)
        if validated is None:
            return None
        completed += 1
        tokens_out, decode_ms, max_streams = validated
        total_tokens += tokens_out
        total_decode_ms += decode_ms
        if max_streams == n:
            reached_n = True

    if completed == 0 or not reached_n:
        return None

    return n * 1000 * total_tokens / total_decode_ms
