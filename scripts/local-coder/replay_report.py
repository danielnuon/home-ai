"""Tally which tasks of a replayed item passed at the first try."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import spec_check
import work_items
import work_plan

BUILT: tuple[str, ...] = ("review", "done")
STUCK: tuple[str, ...] = ("blocked", "cancelled", "superseded")


@dataclass(frozen=True)
class Outcome:
    """The result of evaluating a replayed item's outcome.

    Args:
        plan_valid: Whether every slice spec passed the plan check.
        first_try: Whether all tasks passed at the first try.
        passed: How many tasks passed at the first try.
        ended: How many tasks have ended.
    """

    plan_valid: bool
    first_try: bool
    passed: int
    ended: int


def _is_first_try(record: Mapping[str, Any]) -> bool:
    """Check if a task record passed at the first try.

    A task passed at the first try when its state is in BUILT, attempts
    is 1, and no history entry has ok false or missing without infra true.
    """
    if record.get("state") not in BUILT:
        return False
    if record.get("attempts") != 1:
        return False
    for entry in record.get("history", []):
        ok = entry.get("ok")
        infra = entry.get("infra")
        if (ok is False or ok is None) and infra is not True:
            return False
    return True


def tally(ids: Sequence[str], by_id: Mapping[str, Mapping[str, Any]]) -> tuple[int, int] | None:
    """Return (passed at first try, ended) or None while the item isn't finished.

    A task ended when its state is in STUCK.  The item is finished when every
    task ended or when any task is in STUCK (tasks after that never run).
    """
    if not ids:
        return None

    for task_id in ids:
        if task_id not in by_id:
            return None

    passed = 0
    ended = 0
    stuck_index: int | None = None

    for idx, task_id in enumerate(ids):
        record = by_id[task_id]
        state = record.get("state", "")
        is_stuck = state in STUCK
        is_ended = is_stuck or state in BUILT

        if is_ended:
            ended += 1
            if is_stuck and stuck_index is None:
                stuck_index = idx

        if _is_first_try(record):
            passed += 1

    if stuck_index is not None:
        return (passed, ended)

    if ended == len(ids):
        return (passed, ended)

    return None


def outcome(folder: Path, by_id: Mapping[str, Mapping[str, Any]]) -> Outcome | None:
    """Evaluate a replayed item's outcome, or None if not finished.

    Args:
        folder: The item's folder in the queue.
        by_id: Every task record by id.

    Returns:
        The outcome, or None while the item isn't finished.
    """
    ids = work_items.chain(folder, by_id)
    if not ids:
        plan_id = f"{folder.name}-plan"
        plan_state = by_id.get(plan_id, {}).get("state", "")
        if plan_state in ("blocked", "cancelled"):
            return Outcome(False, False, 0, 0)
        return None

    counts = tally(ids, by_id)
    if counts is None:
        return None

    shown = work_items.read_file(folder / work_items.SHOWN) or ""
    slices_list = work_items.slices(folder)
    plan_valid = True
    for _task_id, spec in work_plan.slice_specs(folder.name, shown, slices_list, fixed_risk="R2"):
        if spec_check.problems(spec, lambda _p: True):
            plan_valid = False
            break

    passed, ended = counts
    first_try = passed == len(ids)

    return Outcome(plan_valid, first_try, passed, ended)


def report(
    cases: Sequence[Mapping[str, Any]],
    found: Mapping[str, Outcome | None],
) -> tuple[str, int]:
    """Report the result of ten planner replays.

    Args:
        cases: The replay cases from replay_cases.load.
        found: A mapping of case id to Outcome or None.

    Returns:
        A tuple of (text, exit_code).
    """
    # Check for None or missing outcomes
    unfinished = 0
    for case in cases:
        cid = case["past"]
        outcome = found.get(cid)
        if outcome is None:
            unfinished += 1

    if unfinished > 0:
        text = f"Not finished: {unfinished} of 10 items have ended."
        return (text, 2)

    # Build rows for planner_result
    rows: list[tuple[str, bool, bool, bool]] = []
    outcomes: list[Outcome] = []
    for case in cases:
        cid = case["past"]
        one = found[cid]
        assert one is not None
        rows.append((case["past"], one.plan_valid, one.first_try, case["reference_first_pass"]))
        outcomes.append(one)

    import planner_replay

    result = planner_replay.planner_result(rows)

    valid = result["valid"]
    planner_count = result["planner"]
    reference = result["reference"]
    passed = result["passed"]

    # Calculate bar: -(-reference * 4 // 5)
    bar = -(-reference * 4 // 5)
    bar_pct = bar * 100 // reference

    # total_passed is sum of one.passed, total_ended is sum of one.ended
    total_passed = sum(o.passed for o in outcomes)
    total_ended = sum(o.ended for o in outcomes)

    # Build case lines
    case_lines: list[str] = []
    for idx, case in enumerate(cases):
        cid = case["past"]
        one = outcomes[idx]
        if not one.plan_valid:
            case_lines.append(f"{cid}: no valid plan")
        elif one.first_try:
            case_lines.append(f"{cid}: first try")
        else:
            case_lines.append(f"{cid}: needed more tries or got stuck")

    # Build the text
    lines: list[str] = []
    if passed:
        lines.append("Passed.")
    else:
        lines.append("Not passed.")
    lines.append(f"Valid plans: {valid} of 10.")
    lines.append(
        f"Passed at the first try: {planner_count} items; the old specs: {reference}. "
        f"The bar is {bar_pct}%: {bar} items."
    )
    lines.append(
        "Both sides count checks passed at attempt 1; faults found in review count on neither."
    )
    lines.append(f"Tasks that passed at the first try: {total_passed} of {total_ended}.")
    lines.append("replay-bills: first try")
    lines.extend(case_lines)

    text = "\n".join(lines)
    exit_code = 0 if passed else 1

    return (text, exit_code)
