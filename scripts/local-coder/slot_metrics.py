"""Measure decode throughput per completed local coding attempt."""

from collections.abc import Iterable, Mapping
from statistics import median


def _valid_timing(row: Mapping[str, object]) -> float | None:
    """Return throughput if row has valid timing, else None."""
    tokens_out = row.get("tokens_out")
    decode_ms = row.get("decode_ms")
    if isinstance(tokens_out, bool) or isinstance(decode_ms, bool):
        return None
    if not isinstance(tokens_out, int) or not isinstance(decode_ms, int):
        return None
    if tokens_out < 0 or decode_ms <= 0:
        return None
    max_i64 = 2**63 - 1
    min_i64 = -(2**63)
    if tokens_out > max_i64 or decode_ms > max_i64:
        return None
    if tokens_out < min_i64 or decode_ms < min_i64:
        return None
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
