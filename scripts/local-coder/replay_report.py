"""Tally which tasks of a replayed item passed at the first try."""

from collections.abc import Mapping, Sequence
from typing import Any

BUILT: tuple[str, ...] = ("review", "done")
STUCK: tuple[str, ...] = ("blocked", "cancelled", "superseded")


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
