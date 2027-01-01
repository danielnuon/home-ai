---
id: qs1-split-rules
kind: feature
risk: R2
priority: 5
steps: 25
minutes: 30
data_class: public
allowed_paths:
  - scripts/local-coder/split_work.py
  - tests/aiplatform/test_qs1_split_rules.py
checks:
  - python -m pytest -q tests/aiplatform/test_qs1_split_rules.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/split_work.py tests/aiplatform/test_qs1_split_rules.py
  - ruff format --check scripts/local-coder/split_work.py tests/aiplatform/test_qs1_split_rules.py
  - mypy --follow-imports=silent scripts/local-coder/split_work.py tests/aiplatform/test_qs1_split_rules.py
---
# Split a stuck task: which one

## Goal
A task of a work item that fails for good parks its whole item today. Spec v2 §9.3.7 wants the planner to split it first, at most twice. This new module says which slice is split and why. Nothing calls it yet.

Everything is finished. Do the steps exactly, run the checks, and stop.

## Step 1
Create `scripts/local-coder/split_work.py` with exactly this text:

````python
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
````

## Step 2
Create `tests/aiplatform/test_qs1_split_rules.py` with exactly this text:

````python
"""Which stuck slice is split, and what a split does to the plan (spec v2 §9.3.7)."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import split_work as sw

from tests.aiplatform.test_work_plan import CODE, DOCS

FAILED = {"ok": False, "infra": False, "final": False, "note": "check failed: pytest"}


def blocked(**last: Any) -> dict[str, Any]:
    """A task that failed for good; ``last`` changes its last try."""
    return {"state": "blocked", "history": [FAILED, FAILED | last]}


@pytest.mark.parametrize(
    ("last", "expected"),
    [
        ({}, "check_failed"),
        ({"infra": True, "exit_status": "LimitsExceeded"}, "infra"),
        ({"final": True, "note": "prompt outgrew the CODE context; split"}, "overflow"),
        ({"final": True, "note": "a check is broken"}, "spec_error"),
        ({"exit_status": "LimitsExceeded"}, "steps"),
        ({"exit_status": "TimeExceeded"}, "steps"),
        ({"note": "edited files outside allowed_paths: a.py"}, "outside_paths"),
        ({"note": "no change"}, "no_change"),
    ],
)
def test_the_cause_is_in_the_last_try(last: dict[str, Any], expected: str) -> None:
    """Every ending the queue writes has one cause."""
    assert sw.cause(blocked(**last)) == expected


def test_a_task_someone_stopped_has_no_cause() -> None:
    """A hold, a refused spec and a crash loop say nothing about the slice."""
    assert sw.cause(blocked() | {"held": True}) == ""
    assert sw.cause({"state": "blocked", "history": []}) == ""
    assert sw.cause(blocked() | {"note": "interrupted too often"}) == ""
    assert sw.cause(blocked() | {"held": False, "note": "check failed"}) == "check_failed"


@pytest.mark.parametrize("end", ["i", "t", "c"])
def test_any_task_of_a_slice_can_split_it(end: str) -> None:
    """The slice is split, not the task."""
    by_id = {"idea-1-1i": {"state": "review"}, f"idea-1-1{end}": blocked()}
    assert sw.stuck("idea-1", [CODE, DOCS], by_id) == ("idea-1-1", "check_failed")


def test_a_task_outside_the_slices_is_never_split() -> None:
    """The note and the fixes have no slice."""
    for end in ("note", "fix1", "plan"):
        assert sw.stuck("idea-1", [CODE], {f"idea-1-{end}": blocked()}) is None


@pytest.mark.parametrize(
    "by_id",
    [
        {},
        {"idea-1-1c": {"state": "pending"}},
        {"idea-1-1c": blocked(infra=True)},
        {"idea-1-1c": blocked(final=True)},
        {"idea-1-1c": blocked() | {"held": True}},
        {"idea-1-1c": blocked(), "idea-1-2": blocked()},
        {"idea-1-1c": blocked(), "idea-1-2": {"state": "cancelled"}},
    ],
)
def test_what_is_not_split(by_id: dict[str, Any]) -> None:
    """Nothing stuck, the Mac's fault, the spec's fault, a hold, or more than one trouble."""
    assert sw.stuck("idea-1", [CODE, DOCS], by_id) is None


def test_a_replay_is_never_split() -> None:
    """It measures the first plan."""
    assert sw.stuck("replay-1", [CODE], {"replay-1-1c": blocked()}) is None


def test_a_slice_is_split_twice_at_most() -> None:
    """Each planned slice has its own two splits; the third failure parks."""
    plan = [{**CODE, "stem": f"idea-1-1{end}"} for end in ("x1", "x2")]
    plan.append({**CODE, "stem": "idea-1-2"})
    found = sw.stuck("idea-1", plan, {"idea-1-1x2c": blocked()})
    assert found == ("idea-1-1x2", "check_failed")
    plan[1:2] = [{**CODE, "stem": f"idea-1-1x2{end}"} for end in ("x1", "x2")]
    for stem in ("idea-1-1x1", "idea-1-1x2x1", "idea-1-1x2x2"):
        assert sw.stuck("idea-1", plan, {f"{stem}c": blocked()}) is None
    assert sw.stuck("idea-1", plan, {"idea-1-2c": blocked()}) == ("idea-1-2", "check_failed")


def test_a_slice_without_a_stem_is_named_by_its_place() -> None:
    """Plans from before a split have none."""
    assert sw.stems("idea-1", [CODE, {**DOCS, "stem": "idea-1-7"}, DOCS]) == [
        "idea-1-1",
        "idea-1-7",
        "idea-1-3",
    ]
````

## Boundaries
Only the listed paths. Change nothing else in them. Fix nothing you come across.

## Done when
All checks pass.
