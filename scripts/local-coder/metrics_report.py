"""Aggregate job metrics from queue attempt rows.

Pure Phase 3 input over decoded metrics.jsonl rows; no file access.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, timedelta

import occupancy


def attempt_totals(
    rows: Iterable[Mapping[str, object]],
) -> dict[str, int | float]:
    """Compute aggregate job metrics from attempt rows.

    Consumes *rows* once. For each row, extracts ``result`` and ``wall_s``.
    A valid row has a result of ``"review"``, ``"infra"``, or ``"failed"``
    **and** a finite, non-negative numeric ``wall_s`` (not a boolean).
    Rows with an invalid result or invalid ``wall_s`` increment ``skipped``
    only.  ``attempts`` equals ``review + failed + infra``;
    ``attempts + skipped`` equals the total number of input rows.

    Args:
        rows: Iterable of decoded metrics.jsonl row mappings.

    Returns:
        A dict with keys ``attempts``, ``review``, ``failed``, ``infra``,
        ``skipped``, and ``wall_s`` (sum of valid wall_s values).

    Raises:
        ValueError: If *rows* is not iterable.
    """
    attempts: int = 0
    review: int = 0
    failed: int = 0
    infra: int = 0
    skipped: int = 0
    wall_s: float = 0.0

    for row in rows:
        result = row.get("result")
        wall_s_val = row.get("wall_s")

        # Validate wall_s: must be a number (not bool), finite, non-negative
        valid_wall = (
            wall_s_val is not None
            and not isinstance(wall_s_val, bool)
            and isinstance(wall_s_val, (int, float))
            and math.isfinite(wall_s_val)
            and wall_s_val >= 0
        )

        # Validate result
        if not isinstance(result, str) or result not in (
            "review",
            "infra",
            "failed",
        ):
            skipped += 1
            continue

        if not valid_wall:
            skipped += 1
            continue

        attempts += 1
        if result == "review":
            review += 1
        elif result == "infra":
            infra += 1
        else:
            failed += 1
        wall_s += float(wall_s_val)  # type: ignore[arg-type]

    return {
        "attempts": attempts,
        "review": review,
        "failed": failed,
        "infra": infra,
        "skipped": skipped,
        "wall_s": wall_s,
    }


def _parse_utc_time(ts: object) -> datetime | None:
    """Parse a UTC ISO timestamp string into a timezone-aware datetime.

    Returns None for malformed, non-string, or naive timestamps.

    Args:
        ts: A value that may be a UTC ISO timestamp string.

    Returns:
        A timezone-aware datetime in UTC, or None if unparseable.
    """
    if not isinstance(ts, str):
        return None
    try:
        dt = datetime.fromisoformat(ts)
    except (ValueError, TypeError):
        return None
    if dt.tzinfo is None:
        return None
    return dt.astimezone(UTC)


def week_report(
    samples: Iterable[Mapping[str, object]],
    *,
    started: datetime,
    now: datetime,
) -> dict[str, object]:
    """Measure occupancy over a complete seven-day window.

    Filters *samples* to valid rows within the half-open interval
    ``[max(started, now - timedelta(days=7)), now)``, deduplicates by
    UTC minute (keeping the first valid sample per minute), and passes
    the deduplicated rows to :func:`occupancy.gate_report`.

    Args:
        samples: Iterable of decoded occupancy sample mappings.
        started: UTC-aware datetime when sampling began.
        now: UTC-aware datetime of evaluation.

    Returns:
        A dict with keys ``active``, ``busy``, ``share``, ``passes``,
        ``skipped``, and ``complete``. ``passes`` is always False when
        the window is incomplete. ``skipped`` counts malformed rows.

    Raises:
        ValueError: If *started* or *now* is naive, or *now* is before
            *started*.
    """
    if (
        started.tzinfo is None
        or now.tzinfo is None
        or started.utcoffset() is None
        or now.utcoffset() is None
    ):
        raise ValueError("started and now must be timezone-aware datetimes")
    started = started.astimezone(UTC)
    now = now.astimezone(UTC)
    if now < started:
        raise ValueError("now must not be before started")

    window_start = max(started, now - timedelta(days=7))
    window_end = now

    seen_minutes: set[str] = set()
    valid_rows: list[Mapping[str, object]] = []
    skipped: int = 0

    for sample in samples:
        ts_raw = sample.get("time")
        dt = _parse_utc_time(ts_raw)
        if dt is None:
            skipped += 1
            continue
        if dt >= window_end or dt < window_start:
            continue
        minute_key = dt.strftime("%Y-%m-%dT%H:%M")
        if minute_key in seen_minutes:
            continue
        # Validate counts: must be non-negative ints (not bools), eligible <= ready
        running = sample.get("running")
        ready = sample.get("ready")
        eligible = sample.get("eligible")
        if not (
            isinstance(running, int)
            and not isinstance(running, bool)
            and isinstance(ready, int)
            and not isinstance(ready, bool)
            and isinstance(eligible, int)
            and not isinstance(eligible, bool)
            and running >= 0
            and ready >= 0
            and eligible >= 0
            and eligible <= ready
        ):
            skipped += 1
            continue
        seen_minutes.add(minute_key)
        valid_rows.append(sample)

    gate = occupancy.gate_report(valid_rows)
    skipped += gate["skipped"]

    complete = (now - started) >= timedelta(days=7)
    passes = gate["passes"] if complete else False

    return {
        "active": gate["active"],
        "busy": gate["busy"],
        "share": gate["share"],
        "passes": passes,
        "skipped": skipped,
        "complete": complete,
    }


def wall_summary(seconds: Iterable[float]) -> dict[str, float | int]:
    """Summarize wall-clock measurements with percentiles.

    Validates that every measurement is a finite, non-negative number
    (not a boolean).  Returns samples count, median, 95th-percentile
    (nearest-rank, ceil, one-based) and maximum.

    Args:
        seconds: Iterable of wall-clock durations in seconds.

    Returns:
        A dict with keys ``samples`` (int), ``median_s`` (float),
        ``p95_s`` (float), and ``max_s`` (float).

    Raises:
        ValueError: If *seconds* is empty, or any value is negative,
            infinite, NaN, or a boolean.
    """
    import statistics

    values: list[float] = []
    for v in seconds:
        if isinstance(v, bool):
            raise ValueError("boolean values are not allowed")
        if not isinstance(v, (int, float)):
            raise ValueError(f"non-numeric value: {v!r}")
        if math.isnan(v) or math.isinf(v):
            raise ValueError(f"non-finite value: {v!r}")
        if v < 0:
            raise ValueError(f"negative value: {v!r}")
        values.append(float(v))

    if not values:
        raise ValueError("empty input")

    n = len(values)
    sorted_vals = sorted(values)

    median_s = statistics.median(values)

    # nearest-rank: rank = ceil(0.95 * n), one-based index

    rank = math.ceil(0.95 * n)
    p95_s = sorted_vals[rank - 1]

    max_s = max(values)

    return {
        "samples": n,
        "median_s": median_s,
        "p95_s": p95_s,
        "max_s": max_s,
    }
