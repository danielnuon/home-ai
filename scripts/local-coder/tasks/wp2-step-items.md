---
id: wp2-step-items
kind: feature
risk: R2
priority: 3
steps: 25
minutes: 20
data_class: public
depends_on: [wp2a-add-work]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wp2_step_items.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp2_step_items.py tests/aiplatform/test_wp2a_add_work.py tests/aiplatform/test_lr7_plan_reviews.py tests/aiplatform/test_queue_sampling_clock.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_wp2_step_items.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_wp2_step_items.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: move work items forward between tasks

## Goal
In scripts/local-coder/task_queue.py, take each work item in `queue/work/` one step further between tasks. `work_items` holds all rules; `step_items` only calls it, and `main` runs it before the reviews are planned. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """EXPORT_EVENTS = 40
"""
new = """DECIDE = "reviews.enabled"
\"\"\"While the Owner keeps this file in the queue folder, a local review may approve or send back a
work item.\"\"\"
EXPORT_EVENTS = 40
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """def _step(
    window:"""
new = """def plan_work(q: "Queue") -> None:
    \"\"\"What the supervisor does between tasks: move the work items on, then add reviews.\"\"\"
    step_items(q)
    plan_reviews(q)


def step_items(q: "Queue") -> None:
    \"\"\"Take every work item one step further; ``work_items`` holds the rules.

    Tasks whose branch was merged are done, those of a cancelled item are cancelled, and each item
    gets the tasks it needs next. A branch whose review passed is marked for the integrator, unless
    its risk is above R1 or :data:`DECIDE` is missing. A fault is logged by its type alone, since
    its message could hold the request's words.

    Args:
        q: The queue; no other thread may be changing its waiting or finished tasks.
    \"\"\"
    try:
        for task_id in work_items.merged_with(q.root, merged_ids(q.root), _by_id(q)):
            q.save(q.load(task_id) | {"state": "done"}, "done", "merged by the integrator")
        for task_id in work_items.to_cancel(q.root, _by_id(q)):
            task = q.load(task_id) | {"state": "cancelled"}
            task.pop("review", None)
            q.save(task, "cancelled")
        switch = q.root / DECIDE
        act = switch.is_file() and not switch.is_symlink()
        for task_id in work_items.advance(q.root, _by_id(q), act, now(), q.add_work):
            task = q.load(task_id)
            if task.get("risk") in ("R0", "R1") and task.get("review") != "approve":
                q.save(task | {"review": "approve"}, "approved")
    except Exception as err:  # noqa: BLE001 (one item must not stop the queue)
        q.log(f"moving the work items on failed: {type(err).__name__}")


def _by_id(q: "Queue") -> dict[str, Task]:
    \"\"\"Every task by its id.\"\"\"
    return {task["id"]: task for task in q.tasks()}


def _step(
    window:"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        planner=plan_reviews,
"""
new = """        planner=plan_work,
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_wp2_step_items.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_wp2_step_items.py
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
```

## Read only these
- `sed -n '/^def plan_reviews(/,/^def main(/p' scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
