"""Splitting a slice whose task failed for good into two smaller ones (spec v2 §9.3.7).

The queue has used up a task's retries when it blocks it. Before the whole item parks, the planner
may split that slice in two. A split only changes the stored plan: the slice gives way to its two
halves, whose tasks are built from the branch before it, and everything else follows from the plan.
Each slice may have a ``stem``, the start of its tasks' ids, so that a split renames no other task.

Pure functions: no clock, file, network or queue access. ``work_items`` and ``task_queue`` call
them. Off without the Owner's :data:`SWITCH` file in the queue folder.
"""

import re
from collections.abc import Mapping, Sequence
from typing import Any

import repair_path

SWITCH = "split.enabled"
"""The file in the queue folder that turns splitting on; its content is not read."""
ENDINGS = ("i", "t", "c", "")
"""What follows a stem in the ids of its tasks (``work_plan.slice_specs``)."""
HALVES = re.compile(r"(?:x[12])+$")
"""The end of a stem that came from splits; without it, the stem of the planned slice."""
NEVER = ("replay-",)
"""Items that are never split: a replay measures the planner's first plan."""
REASONS = {
    "steps": "An agent ran out of steps or time on it.",
    "overflow": "It did not fit in the agent's context.",
    "outside_paths": "An agent changed files outside the slice.",
    "no_change": "An agent changed nothing.",
    "check_failed": "The work did not pass its checks.",
}
"""What the planner is told, by failure cause. A cause that isn't here is never split."""


def stems(item: str, slices: Sequence[Mapping[str, Any]]) -> list[str]:
    """The stem of each slice: its own ``stem``, else ``<item>-<n>`` counted from 1."""
    return [str(s.get("stem") or f"{item}-{n}") for n, s in enumerate(slices, start=1)]


def cause(task: Mapping[str, Any]) -> str:
    """Why a blocked task failed for good.

    From the last entry of its ``history``, the first that applies:

    - no entry, or the task is ``held`` (someone blocked it on purpose), or its own ``note`` starts
      with "interrupted": ``""``;
    - ``infra`` is true: ``"infra"``;
    - ``note`` has "outgrew the CODE context": ``"overflow"``;
    - ``final`` is true: ``"spec_error"`` (its checks or its front matter are wrong);
    - ``exit_status`` is ``LimitsExceeded`` or ``TimeExceeded``: ``"steps"``;
    - ``note`` starts with "edited files outside allowed_paths": ``"outside_paths"``;
    - ``note`` starts with "no change": ``"no_change"``;
    - otherwise ``"check_failed"``.

    Args:
        task: The queue's record.

    Returns:
        The cause, as ``heal.ACTIONS`` names them, or ``""``.
    """
    history = task.get("history") or []
    interrupted = str(task.get("note", "")).startswith("interrupted")
    if not history or task.get("held") is True or interrupted:
        return ""
    last = history[-1]
    note = str(last.get("note", ""))
    rules = (
        (last.get("infra") is True, "infra"),
        ("outgrew the CODE context" in note, "overflow"),
        (last.get("final") is True, "spec_error"),
        (last.get("exit_status") in ("LimitsExceeded", "TimeExceeded"), "steps"),
        (note.startswith("edited files outside allowed_paths"), "outside_paths"),
        (note.startswith("no change"), "no_change"),
    )
    return next((name for applies, name in rules if applies), "check_failed")


def stuck(
    item: str, slices: Sequence[Mapping[str, Any]], by_id: Mapping[str, Mapping[str, Any]]
) -> tuple[str, str] | None:
    """The slice to split now, as ``(stem, cause)``, or None.

    None when the item's id starts with one of :data:`NEVER`; when not exactly one task of the
    slices is ``blocked``, or any is ``cancelled``; when the :func:`cause` has no entry in
    :data:`REASONS`; or when ``repair_path.proposal`` does not answer ``"split"``. Its history has
    one ``split`` event for each split the planned slice had before: a slice that became ``n``
    slices had ``n - 1``. So the third failure parks (``heal.MAX_REPAIRS``).

    Args:
        item: The work item's id.
        slices: Its stored slices.
        by_id: Every task record by id.

    Returns:
        The stem and the cause, or None.
    """
    if item.startswith(NEVER):
        return None
    names = stems(item, slices)
    found = [(s, by_id[s + e]) for s in names for e in ENDINGS if s + e in by_id]
    failed = [(s, t) for s, t in found if t["state"] == "blocked"]
    if len(failed) != 1 or any(t["state"] == "cancelled" for _, t in found):
        return None
    stem, why = failed[0][0], cause(failed[0][1])
    if why not in REASONS:
        return None
    root = HALVES.sub("", stem)
    splits = sum(HALVES.sub("", s) == root for s in names) - 1
    events = [(root, f"{root}#{n}", "split") for n in range(splits)]
    step = repair_path.proposal(root, why, second_failure=True, events=events)
    return (stem, why) if step == "split" else None
