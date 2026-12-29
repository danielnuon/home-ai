"""Calculate CPU activity percentage from two measured counter sets.

Ticks are macOS cumulative counters (user, system, idle, nice) across all
processors.  ``cpu_percent`` computes busy fraction from the deltas between
two readings.
"""

from __future__ import annotations

Ticks = tuple[int, int, int, int]

_MAX_TICK = 4_294_967_295


def _validate_ticks(ticks: object, label: str) -> None:
    """Raise TypeError or ValueError for invalid tick data."""
    if not isinstance(ticks, tuple):
        raise TypeError(f"{label} must be a tuple, not {type(ticks).__name__}")
    if len(ticks) != 4:
        raise ValueError(f"{label} must have exactly 4 elements, got {len(ticks)}")
    for i, val in enumerate(ticks):
        if isinstance(val, bool):
            raise TypeError(f"{label}[{i}] is a bool, not int")
        if not isinstance(val, int):
            raise TypeError(f"{label}[{i}] must be int, not {type(val).__name__}")
        if val < 0 or val > _MAX_TICK:
            raise ValueError(f"{label}[{i}]={val} out of 0..{_MAX_TICK}")


def cpu_percent(previous: Ticks | None, current: Ticks | None) -> float | None:
    """Return CPU busy percentage from two cumulative tick samples.

    Args:
        previous: First sample (user, system, idle, nice).  Must be a 4-tuple
            of non-negative 32-bit integers.  Pass ``None`` to indicate a
            missing sample.
        current: Second sample in the same format.  Must be a 4-tuple of
            non-negative 32-bit integers, each element greater than or equal
            to the corresponding element in *previous*.

    Returns:
        A float rounded to one decimal place representing CPU busy percentage,
        or ``None`` when a sample is missing or deltas are zero.

    Raises:
        TypeError: If either sample is not a tuple of four ints (bools
            excluded).
        ValueError: If any counter is negative or exceeds 2^32-1, or if
            any counter decreased (including wrap-around resets).
    """
    if previous is None or current is None:
        return None

    _validate_ticks(previous, "previous")
    _validate_ticks(current, "current")

    total_delta = 0
    busy_delta = 0
    for i in range(4):
        delta = current[i] - previous[i]
        if delta < 0:
            raise ValueError(
                f"counter[{i}] decreased: previous={previous[i]}, current={current[i]}"
            )
        total_delta += delta
        if i in (0, 1, 3):  # user, system, nice
            busy_delta += delta

    if total_delta == 0:
        return None

    return round(busy_delta / total_delta * 100, 1)
