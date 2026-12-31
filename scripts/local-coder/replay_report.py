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
