"""Rotate through three distinct seeded diffs daily."""

from collections.abc import Iterable
from datetime import date

from merge_policy import SEEDED_WINDOW


def select_seeds(ids: Iterable[str], day: date) -> tuple[str, str, str]:
    """Select three distinct seeded ids for *day* from *ids*.

    Deduplicates and sorts the supplied fixture ids.  Requires at least
    three distinct non-blank ids and rejects any blank entry with
    ``ValueError``.

    The rotation starts at ``(3 * (day.toordinal() - 1)) % len(pool)``
    and takes three consecutive ids cyclically.

    Args:
        ids: Iterable of fixture id strings.
        day: The date to select seeds for.

    Returns:
        Three distinct nonblank ids in cyclic order from the sorted pool.

    Raises:
        ValueError: If any entry is blank or fewer than three distinct
            non-blank ids remain after deduplication.
    """
    # Collect all ids, rejecting blanks immediately
    seen: set[str] = set()
    distinct: list[str] = []
    for item in ids:
        if not item or not item.strip():
            raise ValueError("blank entry in ids")
        if item not in seen:
            seen.add(item)
            distinct.append(item)

    if len(distinct) < 3:
        raise ValueError(f"need at least 3 distinct non-blank ids, got {len(distinct)}")

    # Sort for deterministic ordering
    pool: list[str] = sorted(distinct)
    n = len(pool)

    # Compute start index
    start = (3 * (day.toordinal() - 1)) % n

    return (pool[start % n], pool[(start + 1) % n], pool[(start + 2) % n])


def catch_history(
    rows: Iterable[tuple[date, str, bool]],
) -> list[bool]:
    """Collapse reviewer seed verdicts and return the newest window.

    Each row is ``(day, seed_id, caught)`` in sample order within that day.
    Collapses identical retries per ``(day, id)`` keeping the first value.
    Rejects conflicting duplicates, blank ids and non-bools with
    ``ValueError``.  Sorts by day (stable within the day) and returns only
    the newest :data:`SEEDED_WINDOW` catches in chronological order.

    Args:
        rows: Iterable of (day, seed_id, caught) tuples.

    Returns:
        The newest SEEDED_WINDOW bools in chronological order.

    Raises:
        ValueError: If any seed id is blank or any caught value is not bool.
        ValueError: If a (day, id) pair appears with conflicting caught values.
    """
    # Collect rows, validating and deduplicating
    seen: dict[tuple[date, str], bool] = {}
    for row in rows:
        day, seed_id, caught = row
        if not seed_id or not seed_id.strip():
            raise ValueError("blank seed id")
        if not isinstance(caught, bool):
            raise ValueError("caught must be bool")
        key = (day, seed_id)
        if key in seen:
            if seen[key] is not caught:
                raise ValueError(f"conflicting duplicate for ({day}, {seed_id})")
        else:
            seen[key] = caught

    # Sort by day (stable, preserving within-day order)
    sorted_rows: list[tuple[date, str, bool]] = sorted(
        ((d, sid, c) for (d, sid), c in seen.items()),
        key=lambda r: r[0],
    )

    # Return the newest SEEDED_WINDOW catches
    window = sorted_rows[-SEEDED_WINDOW:]
    return [c for (_, _, c) in window]
