"""A stuck task is split and its item goes on, in a real queue folder without a model or git."""

import json
from pathlib import Path
from typing import Any

import pytest

from tests.aiplatform import test_wp2_step_items as steps
from tests.aiplatform.test_work_plan import CODE, DOCS, plan

tq, wi = steps.tq, steps.wi
q = steps.q
HALVES = [CODE, {**CODE, "test_file": "tests/aiplatform/test_count_half.py"}]
FAIL = {"ok": False, "infra": False, "final": False, "note": "check failed: pytest"}


def fail(q: Any, task_id: str) -> None:
    """Two failed tries, recorded by the queue itself."""
    for _ in range(2):
        q.finish(q.claim(q.load(task_id)), dict(FAIL))
    assert q.load(task_id)["state"] == "blocked"


def start(q: Any) -> None:
    """An approved item with two slices, whose first code task failed for good."""
    steps.built(q)
    folder = q.root / wi.FOLDER / steps.ITEM
    wi.store_answer(folder, "plan", {"version": 1, "slices": plan(CODE, DOCS)})
    tq.step_items(q)
    steps.put(q, "idea-1-note", state="pending", depends_on=["idea-1-2"])
    steps.put(q, "idea-1-1c", state="pending")
    fail(q, "idea-1-1c")


def split(q: Any, stem: str, answer: list[dict[str, Any]], monkeypatch: Any) -> Any:
    """Run the planner's task with a made-up answer, as the queue would."""
    task = q.claim(q.load(f"{stem}-split"))
    folder = q.root / "made-up"
    folder.mkdir(exist_ok=True)
    (folder / "patch.diff").write_text("made up")
    monkeypatch.setattr(tq, "sh", lambda *_a, **_k: 0)
    monkeypatch.setattr(
        tq, "run_agent", lambda *_a: ({"task_dir": str(folder), "base": "a" * 40}, "")
    )
    monkeypatch.setattr(tq, "read_plan", lambda *_a: {"version": 1, "slices": list(answer)})
    q.finish(task, tq.execute(task, "origin/main", q))
    return q.load(f"{stem}-split")


def states(q: Any) -> dict[str, str]:
    """Every task's state."""
    return {t["id"]: t["state"] for t in q.tasks()}


def test_without_the_switch_it_parks(q: Any) -> None:
    """Off until the Owner's file is there; a link is not the file."""
    start(q)
    tq.step_items(q)
    assert steps.shown(q) == ("parked", "a task is stuck; splitting it is switched off")
    (q.root / "other").write_text("")
    (q.root / "split.enabled").symlink_to(q.root / "other")
    tq.step_items(q)
    assert steps.shown(q)[0] == "parked"
    assert "idea-1-1-split" not in steps.ids(q)


def test_a_split_replaces_the_slice_and_the_item_goes_on(
    q: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The halves start from main, and what came after the slice waits for the second half."""
    start(q)
    (q.root / "split.enabled").write_text("")
    tq.step_items(q)
    assert steps.shown(q) == ("building", "splitting a stuck task")
    job = q.load("idea-1-1-split")
    assert (job["job"], job["work_step"], job["work_item"]) == ("plan", "split", "idea-1")
    count = len(q.tasks())
    tq.step_items(q)
    assert len(q.tasks()) == count
    assert split(q, "idea-1-1", HALVES, monkeypatch)["state"] == "done"
    tq.step_items(q)
    tq.step_items(q)
    now = states(q)
    assert {now[f"idea-1-1{e}"] for e in "itc"} == {"superseded"}
    assert q.load("idea-1-1c")["replaced_by"] == ["idea-1-1x2c"]
    assert [t["id"] for t in q.eligible()] == ["idea-1-1x1i"]
    assert q.load("idea-1-1x1i")["depends_on"] == []
    assert q.load("idea-1-1x2i")["depends_on"] == ["idea-1-1x1c"]
    by_id = {t["id"]: t for t in q.tasks()}
    assert tq.resolved_deps(q.load("idea-1-2"), by_id) == ["idea-1-1x2c"]
    folder = q.root / wi.FOLDER / steps.ITEM
    assert wi.chain(folder, by_id)[-2:] == ["idea-1-2", "idea-1-note"]
    for task_id in wi.chain(folder, by_id):
        steps.put(q, task_id, state="review", branch=f"local/{task_id}")
    assert q.base_for(q.load("idea-1-2")) == "refs/heads/local/idea-1-1x2c"
    tq.step_items(q)
    assert steps.shown(q) == ("review", "built; waits for a review")


def test_a_refused_answer_is_tried_again_and_then_parks(
    q: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The plan stays as it was, and the reason goes to the planner and not to Brain."""
    start(q)
    (q.root / "split.enabled").write_text("")
    tq.step_items(q)
    plan_file = q.root / wi.FOLDER / steps.ITEM / wi.PLAN
    before = plan_file.read_text()
    first = split(q, "idea-1-1", [CODE, CODE], monkeypatch)
    assert first["state"] == "pending"
    assert first["note"] == "the planner's answer was refused"
    assert "same test file" in json.dumps(first["history"])
    for _ in range(2):
        last = split(q, "idea-1-1", [CODE], monkeypatch)
    assert last["state"] == "blocked"
    assert plan_file.read_text() == before
    tq.step_items(q)
    assert steps.shown(q) == ("parked", "a task is stuck and could not be split")


@pytest.mark.parametrize("next_one", ["waiting", "blocked"])
def test_a_late_split_leaves_finished_work_alone(
    q: Any, monkeypatch: pytest.MonkeyPatch, next_one: str
) -> None:
    """The task was retried and passed while its split waited, whatever came after it."""
    start(q)
    (q.root / "split.enabled").write_text("")
    tq.step_items(q)
    plan_file = q.root / wi.FOLDER / steps.ITEM / wi.PLAN
    before = plan_file.read_text()
    for end in "itc":
        steps.put(q, f"idea-1-1{end}", state="review", branch=f"local/idea-1-1{end}")
    if next_one == "blocked":
        fail(q, "idea-1-2")
    late = split(q, "idea-1-1", HALVES, monkeypatch)
    assert late["state"] == "blocked"
    assert late["note"] == "the task is not stuck any more; nothing to split"
    assert plan_file.read_text() == before
    tq.step_items(q)
    now = states(q)
    assert {now[f"idea-1-1{end}"] for end in "itc"} == {"review"}
    assert not [task_id for task_id in now if "x1" in task_id or "x2" in task_id]


def test_a_split_of_a_half_and_then_no_more(q: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The second failure splits a half; the third parks the item."""
    start(q)
    (q.root / "split.enabled").write_text("")
    tq.step_items(q)
    split(q, "idea-1-1", HALVES, monkeypatch)
    for _ in range(2):
        tq.step_items(q)
    steps.put(q, "idea-1-1x1i", state="review")
    fail(q, "idea-1-1x1t")
    tq.step_items(q)
    again = [{**CODE, "test_file": f"tests/aiplatform/test_{n}.py"} for n in "ab"]
    assert split(q, "idea-1-1x1", again, monkeypatch)["state"] == "done"
    for _ in range(2):
        tq.step_items(q)
    assert [t["id"] for t in q.eligible()] == ["idea-1-1x1x1i"]
    by_id = {t["id"]: t for t in q.tasks()}
    assert tq.resolved_deps(q.load("idea-1-1x2i"), by_id) == ["idea-1-1x1x2c"]
    assert tq.resolved_deps(q.load("idea-1-2"), by_id) == ["idea-1-1x2c"]
    fail(q, "idea-1-1x1x1i")
    tq.step_items(q)
    assert steps.shown(q) == ("parked", "a task is stuck")


def test_cancelling_the_item_stops_the_split(q: Any) -> None:
    """The planner's waiting task goes with the rest."""
    start(q)
    (q.root / "split.enabled").write_text("")
    tq.step_items(q)
    (q.root / wi.FOLDER / steps.ITEM / wi.CANCELLED).write_text("{}")
    tq.step_items(q)
    assert states(q)["idea-1-1-split"] == "cancelled"


def test_only_the_queue_makes_a_split_task(tmp_path: Path) -> None:
    """A spec from the inbox with such an id has no work item and is refused."""
    queue = tq.Queue(tmp_path / "q")
    outcome = tq.execute({"id": "x-1-split", "attempts": 1, "job": "plan"}, "origin/main", queue)
    assert outcome["final"] is True
