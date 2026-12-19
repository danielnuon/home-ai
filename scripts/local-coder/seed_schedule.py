"""Rotate through three distinct seeded diffs daily."""

from collections.abc import Iterable
from datetime import date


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
        A 3-tuple of distinct, sorted, non-blank ids.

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
