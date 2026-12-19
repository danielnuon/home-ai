"""Evaluate ten paired planner replays against the first-pass floor.

This module provides a single pure-computation function that validates
and summarises planner replay data without performing any I/O, scheduling
replay jobs, or recording timers.
"""

from collections.abc import Iterable


def planner_result(
    rows: Iterable[tuple[str, bool, bool, bool]],
) -> dict[str, int | bool]:
    """Validate and summarise planner replay rows.

    Args:
        rows: An iterable of 4-tuples ``(past_id, all_specs_valid,
            planner_first_pass, reference_first_pass)``.  Exactly ten
            unique nonblank *past_id* values are required and every
            flag must be a genuine ``bool``.

    Returns:
        A dict with keys:

        - ``valid`` (int): count of rows whose ``all_specs_valid`` is True.
        - ``planner`` (int): count of rows where both ``all_specs_valid``
          and ``planner_first_pass`` are True.
        - ``reference`` (int): count of rows where both ``all_specs_valid``
          and ``reference_first_pass`` are True.
        - ``passed`` (bool): True when all ten rows are valid, the
          reference count is nonzero, and ``planner * 5 >= reference * 4``.

    Raises:
        ValueError: If the input does not contain exactly ten unique
            nonblank ids, or if any flag is not a genuine bool.
    """
    seen_ids: set[str] = set()
    valid_count = 0
    planner_count = 0
    reference_count = 0

    for row in rows:
        past_id, all_specs_valid, planner_first_pass, reference_first_pass = row

        if (
            not isinstance(all_specs_valid, bool)
            or not isinstance(planner_first_pass, bool)
            or not isinstance(reference_first_pass, bool)
        ):
            raise ValueError("All flag values must be genuine bools")

        if not isinstance(past_id, str) or past_id.strip() == "":
            raise ValueError("past_id must be a nonblank string")

        if past_id in seen_ids:
            raise ValueError(f"Duplicate id: {past_id}")
        seen_ids.add(past_id)

        if all_specs_valid:
            valid_count += 1
            if planner_first_pass:
                planner_count += 1
            if reference_first_pass:
                reference_count += 1

    if len(seen_ids) != 10:
        raise ValueError(f"Expected exactly 10 unique nonblank ids, got {len(seen_ids)}")

    passed = valid_count == 10 and reference_count > 0 and planner_count * 5 >= reference_count * 4

    return {
        "valid": valid_count,
        "planner": planner_count,
        "reference": reference_count,
        "passed": passed,
    }
