"""Tests that one damaged plan stops no other item, and that the Owner's switch takes back."""

import json
from typing import Any

import pytest

from tests.aiplatform import test_wp2_step_items as base
from tests.aiplatform.test_work_plan import CODE, plan

q = base.q
"""The queue with one new request."""


def without(key: str) -> dict[str, Any]:
    """A planned slice that lost one key."""
    return {name: value for name, value in plan(CODE)[0].items() if name != key}


@pytest.mark.parametrize(
    "slices",
    [
        *[[without(key)] for key in sorted(CODE)],
        [plan(CODE)[0] | {"kind": "tests"}, {}],
        ["words"],
        [None],
        None,
        7,
        {"a": 1},
    ],
)
def test_a_damaged_plan_stops_only_its_item(q: Any, slices: Any) -> None:
    """The item before it in order is damaged; the good one still gets its tasks."""
    base.built(q)
    other = q.root / base.wi.FOLDER / "a-damaged"
    other.mkdir()
    for name in (base.wi.REQUEST, base.wi.SHOWN, base.wi.REQUIREMENTS, base.wi.APPROVED):
        (other / name).write_text((q.root / base.wi.FOLDER / base.ITEM / name).read_text())
    (other / base.wi.PLAN).write_text(json.dumps({"version": 1, "slices": slices}))
    base.record(q, reverted=False)
    base.tq.step_items(q)
    assert base.wi.slices(other) == []
    assert [q.load(task_id)["state"] for task_id in base.CHAIN] == ["done"] * 4
    states = {row["id"]: row["state"] for row in base.wi.view(q.root)}
    assert states == {"a-damaged": "planning", base.ITEM: "merged"}


def test_a_plan_that_works_is_kept(q: Any) -> None:
    """The check changes nothing in it."""
    base.built(q)
    assert base.wi.slices(q.root / base.wi.FOLDER / base.ITEM) == plan(CODE)


def test_removing_the_switch_takes_the_approval_back(q: Any) -> None:
    """Once, and it comes back with the switch; a branch outside work items keeps its own."""
    base.built(q, local_review=base.APPROVES)
    switch = q.root / base.tq.DECIDE
    switch.write_text("")
    base.tq.step_items(q)
    assert base.reviews(q)[-1] == "approve"
    q.save(q.load(base.CHAIN[0]) | {"id": "plain", "work_item": "", "review": "approve"}, "made up")
    switch.unlink()
    base.tq.step_items(q)
    assert "review" not in q.load(base.CHAIN[-1])
    assert q.load("plain")["review"] == "approve"
    assert base.last_event(q)["event"] == "approval withdrawn"
    events = (q.root / "events.jsonl").read_text()
    base.tq.step_items(q)
    assert (q.root / "events.jsonl").read_text() == events
    switch.write_text("")
    base.tq.step_items(q)
    assert base.reviews(q)[-1] == "approve"
