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
