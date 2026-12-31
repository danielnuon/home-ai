"""Compute one comparison-slice cost from all its attempts.

Aggregates attempt rows for a single slice and returns total model and wall
seconds.  All attempts are included regardless of outcome.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Iterable, Mapping


def _validate_ids(ids: Collection[str]) -> set[str]:
    """Return the validated set of slice IDs.

    Args:
        ids: A nonempty collection of distinct, nonblank strings.

    Returns:
        A set of the validated IDs.

    Raises:
        ValueError: If *ids* is empty, contains duplicates, blank entries,
            or is a bare string.
    """
    if isinstance(ids, (str, bytes)):
        raise ValueError("ids must be a collection of strings, not a bare string")
    if not ids:
        raise ValueError("ids must not be empty")
    seen: set[str] = set()
    for item in ids:
        if not isinstance(item, str):
            raise ValueError(f"all IDs must be strings, got {type(item).__name__}")
        if not item.strip():
            raise ValueError("IDs must not be blank")
        if item in seen:
            raise ValueError(f"duplicate ID: {item!r}")
        seen.add(item)
    return seen


def _is_non_bool_number(value: object) -> bool:
    """Return True if *value* is a number but not a bool."""
    return not isinstance(value, bool) and isinstance(value, (int, float))


def _validate_numeric(value: object, name: str, *, nonnegative: bool = True) -> float:
    """Validate a numeric field and return its float value.

    Args:
        value: The value to validate.
        name: Field name for error messages.
        nonnegative: Whether the value must be >= 0.

    Returns:
        The numeric value as a float.

    Raises:
        ValueError: If *value* is missing, not numeric, not finite,
            or out of range.
    """
    if value is None:
        raise ValueError(f"row missing '{name}'")
    if isinstance(value, bool):
        raise ValueError(f"'{name}' must not be a bool")
    if not isinstance(value, (int, float)):
        raise ValueError(f"'{name}' must be numeric")
    value = float(value)
    if nonnegative and value < 0:
        raise ValueError(f"'{name}' must be nonnegative")
    if not math.isfinite(value):
        raise ValueError(f"'{name}' must be finite")
    return value


def _validate_row(row: Mapping[str, object]) -> tuple[str, int, float, float, float]:
    """Validate and unpack a single attempt row.

    Args:
        row: A mapping with keys ``id``, ``attempt``, ``prefill_ms``,
            ``decode_ms``, and ``wall_s``.

    Returns:
        A tuple of (row_id, attempt, prefill_ms, decode_ms, wall_s).

    Raises:
        ValueError: If any required field is missing or invalid.
    """
    row_id = row.get("id")
    if row_id is None:
        raise ValueError("row missing 'id'")
    if not isinstance(row_id, str):
        raise ValueError(f"'id' must be a string, got {type(row_id).__name__}")
    if not row_id.strip():
        raise ValueError("'id' must not be blank")

    attempt = row.get("attempt")
    if attempt is None:
        raise ValueError("row missing 'attempt'")
    if isinstance(attempt, bool) or not isinstance(attempt, int):
        raise ValueError("'attempt' must be an int, not bool")
    if attempt < 1:
        raise ValueError("'attempt' must be >= 1")

    prefill_ms = _validate_numeric(row.get("prefill_ms"), "prefill_ms")
    decode_ms = _validate_numeric(row.get("decode_ms"), "decode_ms")
    wall_s = _validate_numeric(row.get("wall_s"), "wall_s")

    return row_id, attempt, prefill_ms, decode_ms, wall_s


def _ids_with_rows(seen_pairs: set[tuple[str, int]], valid_ids: set[str]) -> None:
    """Ensure every valid ID has at least one row.

    Args:
        seen_pairs: Set of (id, attempt) pairs from all rows.
        valid_ids: Set of valid IDs to check.

    Raises:
        ValueError: If any valid ID has no rows.
    """
    ids_covered = {pair[0] for pair in seen_pairs}
    missing = valid_ids - ids_covered
    if missing:
        raise ValueError(f"expected one or more rows per id; missing: {sorted(missing)}")


def _compute_cost(
    ids: Collection[str],
    rows: Iterable[Mapping[str, object]],
) -> tuple[float, float]:
    """Compute total model and wall seconds for one comparison slice.

    Aggregates all supplied attempts for the given slice IDs, including
    failed or infrastructure attempts.  Returns the sum of model seconds
    (prefill_ms / 1000 + decode_ms / 1000) and wall seconds across every
    valid attempt row.

    Args:
        ids: A nonempty collection of distinct, nonblank string IDs that
            identify the slice.
        rows: An iterable of row mappings.  Each row must have keys
            ``id``, ``attempt``, ``prefill_ms``, ``decode_ms``, and
            ``wall_s``.  Exactly one or more rows must exist per named ID
            and no rows may reference IDs outside *ids*.

    Returns:
        A ``(model_seconds, wall_seconds)`` tuple summed via ``math.fsum``.

    Raises:
        ValueError: If *ids* is empty, contains duplicates or blanks,
            is a bare string, a row is missing or malformed, an
            (id, attempt) pair is duplicated, a row references an unknown
            ID, or a computed value is non-finite.
    """
    valid_ids = _validate_ids(ids)
    seen_pairs: set[tuple[str, int]] = set()
    model_values: list[float] = []
    wall_values: list[float] = []

    for row in rows:
        row_id, attempt, prefill_ms, decode_ms, wall_s = _validate_row(row)

        if row_id not in valid_ids:
            raise ValueError(f"row id {row_id!r} not in provided ids")

        pair = (row_id, attempt)
        if pair in seen_pairs:
            raise ValueError(f"duplicate (id, attempt): {pair}")
        seen_pairs.add(pair)

        model_values.append(prefill_ms / 1000 + decode_ms / 1000)
        wall_values.append(wall_s)

    _ids_with_rows(seen_pairs, valid_ids)

    model_total = math.fsum(model_values)
    wall_total = math.fsum(wall_values)

    if not math.isfinite(model_total) or not math.isfinite(wall_total):
        raise ValueError("computed cost is non-finite")

    return (model_total, wall_total)


def attempt_cost(
    ids: Collection[str],
    rows: Iterable[Mapping[str, object]],
) -> tuple[float, float]:
    """Compute total model and wall seconds for one comparison slice.

    Aggregates all supplied attempts for the given slice IDs, including
    failed or infrastructure attempts.  Returns the sum of model seconds
    (prefill_ms / 1000 + decode_ms / 1000) and wall seconds across every
    valid attempt row.

    Args:
        ids: A nonempty collection of distinct, nonblank string IDs that
            identify the slice.
        rows: An iterable of row mappings.  Each row must have keys
            ``id``, ``attempt``, ``prefill_ms``, ``decode_ms``, and
            ``wall_s``.  Exactly one or more rows must exist per named ID
            and no rows may reference IDs outside *ids*.

    Returns:
        A ``(model_seconds, wall_seconds)`` tuple summed via ``math.fsum``.

    Raises:
        ValueError: If *ids* is empty, contains duplicates or blanks,
            is a bare string, a row is missing or malformed, an
            (id, attempt) pair is duplicated, a row references an unknown
            ID, or a computed value is non-finite.
    """
    try:
        return _compute_cost(ids, rows)
    except (ValueError, TypeError, OverflowError) as _exc:
        raise ValueError("invalid attempt cost") from None


def _validate_slice_id(slice_id: object) -> str:
    """Return *slice_id* if it is a nonblank string, else raise.

    Args:
        slice_id: The value to validate.

    Returns:
        The validated string.

    Raises:
        ValueError: If *slice_id* is not a nonblank string.
    """
    if not isinstance(slice_id, str) or not slice_id.strip():
        raise ValueError("invalid slice costs")
    return slice_id


def _validate_row_id(row: Mapping[str, object]) -> str:
    """Return the row's id if valid, else raise.

    Args:
        row: A row mapping.

    Returns:
        The validated row id string.

    Raises:
        ValueError: If row is not a mapping or id is missing/blank.
    """
    if not isinstance(row, Mapping):
        raise ValueError("invalid slice costs")
    row_id = row.get("id")
    if row_id is None or not isinstance(row_id, str) or not row_id.strip():
        raise ValueError("invalid slice costs")
    return row_id


def slice_times(
    groups: Mapping[str, Collection[str]],
    rows: Iterable[Mapping[str, object]],
) -> dict[str, tuple[float, float]]:
    """Compute per-slice model and wall seconds from all attempts.

    Aggregates attempt rows across multiple slices defined by *groups*,
    calling ``attempt_cost`` per slice.  Returns one (model_seconds,
    wall_seconds) tuple per slice, including every retry.

    Args:
        groups: A nonempty mapping from slice id to a collection of
            distinct task ids belonging to that slice.  Each task id
            must appear in exactly one slice.  Slice ids must be
            nonblank strings.
        rows: An iterable of row mappings.  Only rows whose ``id``
            matches a task id in *groups* are retained; others are
            skipped.

    Returns:
        A mapping from slice id to ``(model_seconds, wall_seconds)``.

    Raises:
        ValueError: If *groups* is not a mapping, is empty, contains
            blank or non-string keys, has duplicate task ids across
            slices, has invalid task-id collections, a row is missing
            or malformed, or a computed value is non-finite.
    """
    try:
        return _slice_times_impl(groups, rows)
    except (ValueError, TypeError, OverflowError):
        raise ValueError("invalid slice costs") from None


def _slice_times_impl(
    groups: Mapping[str, Collection[str]],
    rows: Iterable[Mapping[str, object]],
) -> dict[str, tuple[float, float]]:
    """Internal implementation of slice_times without error wrapping."""
    if not isinstance(groups, Mapping):
        raise ValueError("invalid slice costs")
    if not groups:
        raise ValueError("invalid slice costs")

    # Validate slice ids and task ids, collect all valid task ids
    all_task_ids: set[str] = set()
    task_to_slice: dict[str, str] = {}
    validated_groups: dict[str, set[str]] = {}
    for slice_id, task_ids in groups.items():
        sid = _validate_slice_id(slice_id)
        validated_ids = _validate_ids(task_ids)
        for tid in validated_ids:
            if tid in all_task_ids:
                raise ValueError("invalid slice costs")
            all_task_ids.add(tid)
            task_to_slice[tid] = sid
        validated_groups[sid] = validated_ids

    # Partition rows by slice
    slice_rows: dict[str, list[Mapping[str, object]]] = {sid: [] for sid in validated_groups}
    for row in rows:
        row_id = _validate_row_id(row)
        if row_id in all_task_ids:
            slice_rows[task_to_slice[row_id]].append(row)

    # Compute cost per slice
    result: dict[str, tuple[float, float]] = {}
    for slice_id, task_ids in validated_groups.items():
        result[slice_id] = attempt_cost(task_ids, slice_rows[slice_id])

    return result
