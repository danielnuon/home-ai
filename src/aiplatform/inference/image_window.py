"""Image window: stop_reason for ImageSession.run (spec 8.2, 8.3 mode I)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite

MIN_FREE_GB: float = 50.0
FACTS_MAX_AGE_S: float = 60.0


@dataclass(frozen=True)
class Facts:
    """Snapshot of the Mac's state measured before starting an image job."""

    measured_at: float
    owner_waiting: bool
    coding: bool
    pressure: str
    free_gb: float
    end_requested: bool


def _facts_valid(facts: Facts, now: float) -> bool:
    """Return True if facts are fresh and finite."""
    age = now - facts.measured_at
    return (
        age <= FACTS_MAX_AGE_S
        and age >= 0
        and isfinite(facts.free_gb)
        and isfinite(facts.measured_at)
    )


def stop_reason(facts: Facts, now: float) -> str | None:
    """Return why image work must not start or continue now, or None.

    The first applicable reason wins, in this order:
    1. end_requested
    2. facts too old, from the future, or with non-finite numbers
    3. owner_waiting
    4. coding
    5. pressure other than "normal" or "warning"
    6. free_gb under MIN_FREE_GB
    7. None (all good)

    Args:
        facts: The measured state of the Mac.
        now: The current time in seconds (same epoch as facts.measured_at).

    Returns:
        A reason string or None if image work may proceed.
    """
    reason: str | None = None
    if facts.end_requested:
        reason = "Image mode was ended."
    elif not _facts_valid(facts, now):
        reason = "The Mac's state isn't known."
    elif facts.owner_waiting:
        reason = "The Owner's chat comes first."
    elif facts.coding:
        reason = "A coding job is running."
    elif facts.pressure not in ("normal", "warning"):
        reason = "Memory is short."
    elif facts.free_gb < MIN_FREE_GB:
        reason = "The media drive is nearly full."
    return reason


def reader(
    measure: Callable[[], Facts],
    clock: Callable[[], float],
) -> Callable[[], str | None]:
    """Return the zero-argument stop_reason function for ImageSession.run.

    Args:
        measure: Calls the measurement function to get current Facts.
        clock: Returns the current time.

    Returns:
        A zero-argument callable that returns a reason or None.
    """

    def _stop() -> str | None:
        try:
            facts = measure()
        except (OSError, ValueError):
            return "The Mac's state isn't known."
        return stop_reason(facts, clock())

    return _stop
