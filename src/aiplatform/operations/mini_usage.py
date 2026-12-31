"""Calculate CPU activity percentage from two measured counter sets.

Ticks are macOS cumulative counters (user, system, idle, nice) across all
processors.  ``cpu_percent`` computes busy fraction from the deltas between
two readings.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

Ticks = tuple[int, int, int, int]

_MAX_TICK = 4_294_967_295
_VALID_PAGE_SIZES = (4096, 16384)
_MAX_TOTAL_BYTES = 2**53 - 1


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


def used_bytes(
    page_size: int,
    active: int,
    wired: int,
    compressed: int,
    total_bytes: int,
) -> int | None:
    """Estimate unified memory from active, wired and compressed pages.

    Args:
        page_size: Size of a single memory page.  Must be 4096 or 16384.
        active: Number of active pages.  Must be a non-negative int.
        wired: Number of wired pages.  Must be a non-negative int.
        compressed: Number of compressed pages.  Must be a non-negative int.
        total_bytes: Total available memory in bytes.  Must be strictly
            positive and at most 2^53-1.

    Returns:
        The estimated used memory in bytes, or ``None`` if the estimate
        exceeds ``total_bytes`` or any input is invalid.

    Raises:
        TypeError: If any argument is a bool or not an int.
        ValueError: If page_size is not 4096 or 16384, total_bytes is not
            positive or exceeds 2^53-1, or any page count is negative.
    """
    # Reject bools first (bool is subclass of int).
    for name, val in [
        ("page_size", page_size),
        ("active", active),
        ("wired", wired),
        ("compressed", compressed),
        ("total_bytes", total_bytes),
    ]:
        if isinstance(val, bool):
            raise TypeError(f"{name} must be int, not bool")
        if not isinstance(val, int):
            raise TypeError(f"{name} must be int, not {type(val).__name__}")

    if page_size not in _VALID_PAGE_SIZES:
        raise ValueError(f"page_size must be 4096 or 16384, got {page_size}")

    if total_bytes <= 0 or total_bytes > _MAX_TOTAL_BYTES:
        raise ValueError(
            f"total_bytes must be positive and <= {_MAX_TOTAL_BYTES}, got {total_bytes}"
        )

    max_pages = total_bytes // page_size

    for name, val in [
        ("active", active),
        ("wired", wired),
        ("compressed", compressed),
    ]:
        if val < 0:
            raise ValueError(f"{name} must be non-negative, got {val}")
        if val > max_pages:
            return None

    total_pages = active + wired + compressed
    result = total_pages * page_size

    if result > total_bytes:
        return None

    return result


@dataclass(frozen=True)
class HostSample:
    """A single snapshot of host metrics.

    All fields default to ``None`` so that unknown values remain distinguishable
    from real zeros.
    """

    ticks: Ticks | None = None
    core_count: int | None = None
    gpu_percent: float | None = None
    memory_used_bytes: int | None = None
    memory_total_bytes: int | None = None
    swap_used_bytes: int | None = None
    disk_free_bytes: int | None = None
    disk_total_bytes: int | None = None


def snapshot(
    previous: HostSample | None,
    current: HostSample,
    sampled_at: datetime,
) -> dict[str, object]:
    """Build a plain dict snapshot from two HostSample readings.

    The returned dict contains exactly seven numeric fields from *current*
    (every field except ``ticks``), plus a ``cpu_percent`` computed from the
    tick deltas and a ``sampled_at`` ISO-8601 string.

    Args:
        previous: The prior HostSample.  Only its ``ticks`` field is used;
            all other fields are ignored.  Pass ``None`` when no previous
            reading is available.
        current: The current HostSample.  All fields except ``ticks`` are
            copied into the output dict.
        sampled_at: The wall-clock time at which *current* was measured.
            Stored as an ISO-8601 string with second precision.

    Returns:
        A plain dict with the keys ``core_count``, ``gpu_percent``,
        ``memory_used_bytes``, ``memory_total_bytes``, ``swap_used_bytes``,
        ``disk_free_bytes``, ``disk_total_bytes``, ``cpu_percent``, and
        ``sampled_at``.
    """
    result: dict[str, object] = {}
    result["core_count"] = current.core_count
    result["gpu_percent"] = current.gpu_percent
    result["memory_used_bytes"] = current.memory_used_bytes
    result["memory_total_bytes"] = current.memory_total_bytes
    result["swap_used_bytes"] = current.swap_used_bytes
    result["disk_free_bytes"] = current.disk_free_bytes
    result["disk_total_bytes"] = current.disk_total_bytes
    result["cpu_percent"] = cpu_percent(
        previous.ticks if previous else None,
        current.ticks,
    )
    result["sampled_at"] = sampled_at.isoformat(timespec="seconds")
    return result
