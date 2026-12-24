"""Tests for moving work items forward between tasks."""

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

from tests.aiplatform.test_work_plan import CODE, REQUIREMENTS, plan

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)
wi = tq.work_items

ITEM = "idea-1"
CHAIN = [f"{ITEM}-{end}" for end in ("1i", "1t", "1c", "note")]
SHA = "a" * 40
APPROVES = {"verdict": "approve", "blocks": False, "sha": SHA, "findings": []}


@pytest.fixture
def q(tmp_path: Path) -> Any:
    """A queue with one new request."""
    queue = tq.Queue(tmp_path / "q")
    folder = queue.root / wi.FOLDER / ITEM
    folder.mkdir(parents=True)
    (folder / wi.REQUEST).write_text("secret words")
    return queue


def put(q: Any, task_id: str, **fields: Any) -> None:
    """Change a task the way the queue would."""
    q.save(q.load(task_id) | fields, "made up")


def answer(q: Any, step: str, short: str, body: dict[str, Any]) -> None:
    """The planner task ended and its answer was stored."""
    wi.store_answer(q.root / wi.FOLDER / ITEM, step, body)
    put(q, f"{ITEM}-{short}", state="done")


def approve(q: Any) -> None:
    """The Owner approves the requirements shown."""
    digest = wi.view(q.root)[0]["digest"]
    text = json.dumps({"version": 1, "digest": digest})
    (q.root / wi.FOLDER / ITEM / wi.APPROVED).write_text(text)


def shown(q: Any) -> tuple[str, str]:
    """The item's state and its reason, as Brain gets them."""
    row = wi.view(q.root)[0]
    return row["state"], row["note"]


def ids(q: Any) -> list[str]:
    """Every task's id."""
    return [task["id"] for task in q.tasks()]


def built(q: Any, **last: Any) -> None:
    """Take the item to four finished branches; ``last`` goes on the last of them."""
    tq.step_items(q)
    answer(q, "requirements", "req", REQUIREMENTS)
    tq.step_items(q)
    approve(q)
    tq.step_items(q)
    answer(q, "plan", "plan", {"version": 1, "slices": plan(CODE)})
    tq.step_items(q)
    for task_id in CHAIN:
        put(q, task_id, state="review", sha=SHA, risk="R1")
    put(q, CHAIN[-1], **last)


def last_event(q: Any) -> Any:
    """The newest line of the queue's history."""
    return json.loads((q.root / "events.jsonl").read_text().splitlines()[-1])


def reviews(q: Any) -> list[Any]:
    """What the integrator would read on each branch."""
    return [q.load(task_id).get("review") for task_id in CHAIN]


def record(q: Any, reverted: bool) -> None:
    """The integrator merged the last branch, and maybe undid it."""
    rows = [{"item": CHAIN[-1], "reverted": reverted}]
    (q.root / tq.LEDGER).write_text(json.dumps({"version": 1, "merges": rows}))


def test_a_request_gets_one_planner_task(q: Any) -> None:
    """A second pass adds nothing and writes nothing."""
    tq.step_items(q)
    task = q.load(f"{ITEM}-req")
    assert (task["state"], task["data_class"]) == ("pending", "internal")
    assert (task["work_item"], task["work_step"]) == (ITEM, "requirements")
    assert shown(q) == ("planning", "writing the requirements")
    events = (q.root / "events.jsonl").read_text()
    tq.step_items(q)
    assert ids(q) == [f"{ITEM}-req"]
    assert (q.root / "events.jsonl").read_text() == events


def test_the_whole_way_to_the_build_tasks(q: Any) -> None:
    """Nothing is planned before the Owner approves; then each task waits for the one before."""
    tq.step_items(q)
    answer(q, "requirements", "req", REQUIREMENTS)
    tq.step_items(q)
    assert shown(q)[0] == "wait_owner"
    assert ids(q) == [f"{ITEM}-req"]
    approve(q)
    tq.step_items(q)
    assert q.load(f"{ITEM}-plan")["work_step"] == "plan"
    answer(q, "plan", "plan", {"version": 1, "slices": plan(CODE)})
    tq.step_items(q)
    tasks = [q.load(task_id) for task_id in CHAIN]
    assert [task["state"] for task in tasks] == ["pending"] * 4
    assert [task["depends_on"] for task in tasks[1:]] == [[one] for one in CHAIN[:-1]]
    assert shown(q)[0] == "building"
    assert all("secret" not in (q.root / "tasks" / f"{i}.md").read_text() for i in CHAIN)


def test_a_review_decides_only_while_the_owner_lets_it(q: Any) -> None:
    """The switch must be a plain file; the approval goes on the last branch, once."""
    built(q, local_review=APPROVES)
    switch = q.root / "reviews.enabled"
    tq.step_items(q)
    (q.root / "other").write_text("")
    switch.symlink_to(q.root / "other")
    tq.step_items(q)
    switch.unlink()
    switch.mkdir()
    tq.step_items(q)
    assert reviews(q) == [None] * 4
    switch.rmdir()
    switch.write_text("")
    tq.step_items(q)
    assert reviews(q) == [None, None, None, "approve"]
    assert last_event(q)["event"] == "approved"
    events = (q.root / "events.jsonl").read_text()
    tq.step_items(q)
    assert (q.root / "events.jsonl").read_text() == events


@pytest.mark.parametrize(("risk", "given"), [("R0", "approve"), ("R2", None), (None, None)])
def test_only_low_risk_is_approved(q: Any, risk: str | None, given: str | None) -> None:
    """Anything above R1, or without a risk, waits for a person."""
    built(q, local_review=APPROVES, risk=risk)
    (q.root / tq.DECIDE).write_text("")
    tq.step_items(q)
    assert reviews(q)[-1] == given


def test_a_review_of_another_commit_does_not_count(q: Any) -> None:
    """The branch changed after its review."""
    built(q, local_review=APPROVES | {"sha": "b" * 40})
    (q.root / tq.DECIDE).write_text("")
    tq.step_items(q)
    assert reviews(q) == [None] * 4


def test_a_merge_ends_the_item(q: Any) -> None:
    """The last branch holds the others, so all of them are on main."""
    built(q)
    record(q, reverted=False)
    tq.step_items(q)
    assert [q.load(task_id)["state"] for task_id in CHAIN] == ["done"] * 4
    assert shown(q) == ("merged", "merged")
    event = last_event(q)
    assert (event["event"], event["note"]) == ("done", "merged by the integrator")


def test_an_undone_merge_changes_nothing(q: Any) -> None:
    """The work is not on main."""
    built(q)
    record(q, reverted=True)
    tq.step_items(q)
    assert [q.load(task_id)["state"] for task_id in CHAIN] == ["review"] * 4


def test_a_cancelled_item_stops(q: Any) -> None:
    """What waits or could be merged is cancelled; a running task ends first."""
    built(q, review="approve")
    put(q, CHAIN[0], state="running")
    put(q, CHAIN[1], state="pending")
    (q.root / wi.FOLDER / ITEM / wi.CANCELLED).write_text("{}")
    tq.step_items(q)
    states = [q.load(task_id)["state"] for task_id in CHAIN]
    assert states == ["running", "cancelled", "cancelled", "cancelled"]
    assert "review" not in q.load(CHAIN[-1])
    assert last_event(q)["event"] == "cancelled"
    assert shown(q)[0] == "cancelled"


def test_a_fault_is_logged_without_its_words(q: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The queue goes on, and the request's words stay out of the log."""

    def fail(*_args: Any) -> list[str]:
        raise RuntimeError("secret words")

    monkeypatch.setattr(wi, "advance", fail)
    lines: list[str] = []
    monkeypatch.setattr(q, "log", lines.append)
    tq.step_items(q)
    assert lines == ["moving the work items on failed: RuntimeError"]


def test_items_move_before_reviews_are_added(q: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The supervisor's planner does both, in this order."""
    calls: list[str] = []
    monkeypatch.setattr(tq, "step_items", lambda _q: calls.append("items"))
    monkeypatch.setattr(tq, "plan_reviews", lambda _q: calls.append("reviews"))
    tq.plan_work(q)
    assert calls == ["items", "reviews"]


def test_the_supervisor_uses_it(q: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """``run`` hands ``plan_work`` to the supervisor."""
    seen: list[Any] = []
    monkeypatch.setattr(tq, "supervise", lambda *_a, planner, **_k: seen.append(planner))
    monkeypatch.setattr(tq, "EXPORT_DIR", q.root / "export")
    monkeypatch.setattr(tq.sys, "argv", ["task_queue.py", "run", "--root", str(q.root)])
    tq.main()
    assert seen == [tq.plan_work]
