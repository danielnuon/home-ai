"""Compute per-slice model and wall seconds, validating all attempts."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping

from comparison_cost import slice_times

__all__ = ["measured"]

_ERR = "incomplete comparison evidence"


def _validate_groups(
    groups: Mapping[str, Collection[str]],
) -> set[str]:
    """Validate groups: exactly 20 non-blank keys, nonempty values.

    Returns:
        The set of all task ids across all groups.

    Raises:
        ValueError: On any validation failure.
    """
    if not isinstance(groups, Mapping):
        raise ValueError(_ERR)
    if len(groups) != 20:
        raise ValueError(_ERR)
    all_ids: set[str] = set()
    for key, vals in groups.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError(_ERR)
        if isinstance(vals, str):
            raise ValueError(_ERR)
        if not vals:
            raise ValueError(_ERR)
        for v in vals:
            if not isinstance(v, str) or not v.strip():
                raise ValueError(_ERR)
            if v in all_ids:
                raise ValueError(_ERR)
            all_ids.add(v)
    return all_ids


def _validate_attempts(
    attempts: Mapping[str, int],
    all_ids: set[str],
) -> None:
    """Validate attempts: keys match all_ids, positive int counts.

    Raises:
        ValueError: On any validation failure.
    """
    if set(attempts.keys()) != all_ids:
        raise ValueError(_ERR)
    for count in attempts.values():
        if isinstance(count, bool) or not isinstance(count, int):
            raise ValueError(_ERR)
        if count < 1:
            raise ValueError(_ERR)


def _check_row(
    row: Mapping[str, object],
    all_ids: set[str],
    attempts: Mapping[str, int],
    seen: set[tuple[str, int]],
) -> None:
    """Validate a single row's id and attempt fields."""
    if not isinstance(row, Mapping):
        raise ValueError(_ERR)
    rid = row.get("id")
    if rid is None or not isinstance(rid, str):
        raise ValueError(_ERR)
    att = row.get("attempt")
    if att is None:
        raise ValueError(_ERR)
    if isinstance(att, bool):
        raise ValueError(_ERR)
    if not isinstance(att, int):
        raise ValueError(_ERR)
    expected_count = attempts[rid]
    if att < 1 or att > expected_count:
        raise ValueError(_ERR)
    pair = (rid, att)
    if pair in seen:
        raise ValueError(_ERR)
    seen.add(pair)


def _filter_and_validate_rows(
    rows: Iterable[Mapping[str, object]],
    all_ids: set[str],
    attempts: Mapping[str, int],
) -> list[Mapping[str, object]]:
    """Filter selected rows and validate attempt completeness.

    Returns:
        Filtered rows for slice_times.

    Raises:
        ValueError: On any validation failure.
    """
    seen: set[tuple[str, int]] = set()
    filtered: list[Mapping[str, object]] = []
    for row in rows:
        rid = row.get("id")
        if rid is None or not isinstance(rid, str) or rid not in all_ids:
            continue
        _check_row(row, all_ids, attempts, seen)
        filtered.append(row)

    for tid, count in attempts.items():
        if len({p for p in seen if p[0] == tid}) != count:
            raise ValueError(_ERR)

    return filtered


def measured(
    groups: Mapping[str, Collection[str]],
    attempts: Mapping[str, int],
    rows: Iterable[Mapping[str, object]],
) -> dict[str, tuple[float, float]]:
    """Validate inputs and compute slice costs via slice_times.

    Requires exactly 20 non-blank group keys, each a nonempty list/tuple
    of task ids.  The union of all task ids must match attempts keys
    exactly.  Every selected id must have a contiguous set of attempts
    1..count with no repeats, no bools, no coercions.

    Args:
        groups: Mapping of slice id to task-id collections.
        attempts: Mapping of task id to expected attempt count.
        rows: Iterable of attempt row mappings.

    Returns:
        Per-slice (model_seconds, wall_seconds) from slice_times.

    Raises:
        ValueError: On any validation failure, with message
            "incomplete comparison evidence".
    """
    try:
        all_ids = _validate_groups(groups)
        _validate_attempts(attempts, all_ids)
        filtered = _filter_and_validate_rows(rows, all_ids, attempts)
        return slice_times(groups, filtered)
    except (ValueError, TypeError, OverflowError):
        raise ValueError(_ERR) from None
