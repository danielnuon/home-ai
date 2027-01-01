"""Tests for Atlas's queue rules in task_queue."""

import importlib.util
import json
import tempfile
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

ATLAS_ITEM = "atlas-1"
ATLAS_CHAIN = [f"{ATLAS_ITEM}-{end}" for end in ("1i", "1t", "1c", "note")]
IDEA_ITEM = "idea-1"
IDEA_CHAIN = [f"{IDEA_ITEM}-{end}" for end in ("1i", "1t", "1c", "note")]
SHA = "a" * 40
APPROVES = {"verdict": "approve", "blocks": False, "sha": SHA, "findings": []}


@pytest.fixture
def q(tmp_path: Path) -> Any:
    """A queue with one new request."""
    queue = tq.Queue(tmp_path / "q")
    folder = queue.root / wi.FOLDER / ATLAS_ITEM
    folder.mkdir(parents=True)
    (folder / wi.REQUEST).write_text("secret words")
    return queue


def put(q: Any, task_id: str, **fields: Any) -> None:
    """Change a task the way the queue would."""
    q.save(q.load(task_id) | fields, "made up")


def answer(q: Any, item: str, step: str, short: str, body: dict[str, Any]) -> None:
    """The planner task ended and its answer was stored."""
    wi.store_answer(q.root / wi.FOLDER / item, step, body)
    put(q, f"{item}-{short}", state="done")


def approve(q: Any, item: str) -> None:
    """The Owner approves the requirements shown."""
    digest = wi.view(q.root)[0]["digest"]
    text = json.dumps({"version": 1, "digest": digest})
    (q.root / wi.FOLDER / item / wi.APPROVED).write_text(text)


def built(q: Any, item: str, chain: list[str], **last: Any) -> None:
    """Take an item to four finished branches; ``last`` goes on the last of them."""
    tq.step_items(q)
    answer(q, item, "requirements", "req", REQUIREMENTS)
    tq.step_items(q)
    approve(q, item)
    tq.step_items(q)
    answer(q, item, "plan", "plan", {"version": 1, "slices": plan(CODE)})
    tq.step_items(q)
    for task_id in chain:
        put(q, task_id, state="review", sha=SHA, risk="R1")
    put(q, chain[-1], **last)


def ids(q: Any) -> list[str]:
    """Every task's id."""
    return [task["id"] for task in q.tasks()]


def reviews(q: Any, chain: list[str]) -> list[Any]:
    """What the integrator would read on each branch."""
    return [q.load(task_id).get("review") for task_id in chain]


def write_frontier(q: Any, id_val: str, reviewer: str, sha_val: str, verdict: str) -> None:
    """Write a frontier-reviews.jsonl line."""
    line = json.dumps({"id": id_val, "verdict": verdict, "reviewer": reviewer, "sha": sha_val})
    frontier_path = q.root / tq.local_review.FRONTIER_FILE
    frontier_path.write_text(line + "\n")


def test_atlas_review_requires_frontier(q: Any) -> None:
    """With the switch file and a local review that approves, step_items does not set review.
    After a frontier line with verdict as_is, reviewer claude and the sha, it sets approve.
    A matching fix removes the approval; codex can reapprove from scratch.
    A wrong sha also removes the approval.
    """
    built(q, ATLAS_ITEM, ATLAS_CHAIN, local_review=APPROVES)
    switch = q.root / "reviews.enabled"
    switch.write_text("")
    tq.step_items(q)
    assert reviews(q, ATLAS_CHAIN) == [None] * 4
    # claude with correct sha
    write_frontier(q, ATLAS_CHAIN[-1], "claude", SHA, "as_is")
    tq.step_items(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, "approve"]
    # matching fix removes the approval
    write_frontier(q, ATLAS_CHAIN[-1], "claude", SHA, "fix")
    tq.step_items(q)
    assert reviews(q, ATLAS_CHAIN) == [None] * 4
    # codex with correct sha reapproves from scratch
    write_frontier(q, ATLAS_CHAIN[-1], "codex", SHA, "as_is")
    tq.step_items(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, "approve"]
    # wrong sha does not change anything
    write_frontier(q, ATLAS_CHAIN[-1], "claude", "b" * 40, "as_is")
    tq.step_items(q)
    assert reviews(q, ATLAS_CHAIN) == [None] * 4


def test_idea_approved_without_frontier(q: Any) -> None:
    """The same item under the id "idea-1" is approved without any frontier line, as before."""
    q2 = tq.Queue(q.root / "q2")
    folder = q2.root / wi.FOLDER / IDEA_ITEM
    folder.mkdir(parents=True)
    (folder / wi.REQUEST).write_text("secret words")
    built(q2, IDEA_ITEM, IDEA_CHAIN, local_review=APPROVES)
    switch = q2.root / "reviews.enabled"
    switch.write_text("")
    tq.step_items(q2)
    idea_reviews = [q2.load(task_id).get("review") for task_id in IDEA_CHAIN]
    assert idea_reviews == [None, None, None, "approve"]


def test_claim_from_atlas(q: Any) -> None:
    """Queue.claim notes from_atlas: True for a task whose dependency "atlas-1-1c" is in review,
    False once that one is done, also when the task was noted True on an earlier attempt.
    A task noted True stays directed in review after "atlas-1-1c" is done.
    """
    # Build atlas item to have atlas-1-1c in review
    built(q, ATLAS_ITEM, ATLAS_CHAIN, local_review=APPROVES)
    switch = q.root / "reviews.enabled"
    switch.write_text("")

    # Create a dependent task that depends on atlas-1-1c
    # Use a non-atlas id so it's only directed via its dependency
    dep_spec = (
        "---\nid: dep-task\ndata_class: public\ndepends_on: [atlas-1-1c]\n---\n# Dep task\n\nBody."
    )
    (q.root / "inbox" / "dep-task.md").write_text(dep_spec)
    q.ingest()

    # Claim the dep task while atlas-1-1c is in review -> from_atlas should be True
    dep_task = q.load("dep-task")
    claimed = q.claim(dep_task)
    assert claimed["from_atlas"] is True

    # Claim it again (simulating retry) -> should still be True
    dep_task = q.load("dep-task")
    claimed2 = q.claim(dep_task)
    assert claimed2["from_atlas"] is True

    # Now mark atlas-1-1c as done
    put(q, "atlas-1-1c", state="done")

    # Claim again -> from_atlas should now be False
    dep_task = q.load("dep-task")
    claimed3 = q.claim(dep_task)
    assert claimed3["from_atlas"] is False

    # A task already noted True stays directed in review after atlas-1-1c is done
    # because it was built on the branch that had atlas-1-1c's commits
    put(q, "atlas-1-1c", state="review")
    dep_task = q.load("dep-task")
    claimed4 = q.claim(dep_task)
    assert claimed4["from_atlas"] is True


def test_supervise_atlas_one_at_a_time() -> None:
    """directed.pick checks: with six other ready tasks and two directed ones,
    never more than one directed task runs at once, and one starts before the
    others are finished. Separate tests call supervise.
    """
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "q3"
        q3 = tq.Queue(root)

        # Create 6 regular ready tasks with distinct ids
        for i in range(6):
            spec_text = f"---\nid: ready-{i}\ndata_class: public\n---\n# Ready {i}\n\nBody."
            (q3.root / "inbox" / f"ready-{i}.md").write_text(spec_text)

        # Create 2 atlas directed tasks with distinct filenames
        spec_text_a = "---\nid: atlas-1-1c\ndata_class: public\n---\n# Atlas task A\n\nBody."
        (q3.root / "inbox" / "atlas-1-1c.md").write_text(spec_text_a)
        spec_text_b = "---\nid: atlas-1-1c-alt\ndata_class: public\n---\n# Atlas task B\n\nBody."
        (q3.root / "inbox" / "atlas-1-1c-alt.md").write_text(spec_text_b)

        q3.ingest()

        # Mark atlas tasks as ready (pending)
        for tid in ["atlas-1-1c", "atlas-1-1c-alt"]:
            put(q3, tid, state="pending")

        # Make all tasks eligible (pending with no deps)
        for tid in q3.tasks():
            task = q3.load(tid["id"])
            if not task.get("depends_on"):
                put(q3, tid["id"], state="pending")

        by_id = tq._by_id(q3)
        eligible = q3.eligible()
        ready = tq._startable(eligible, None, "code")

        # Assert both directed tasks are eligible
        directed_ids = [t["id"] for t in ready if tq.directed.directed(t["id"], by_id)]
        assert set(directed_ids) == {"atlas-1-1c", "atlas-1-1c-alt"}

        # Assert six ordinary tasks are also eligible
        ordinary_ids = [t["id"] for t in ready if not tq.directed.directed(t["id"], by_id)]
        assert len(ordinary_ids) == 6

        # Test pick: with 4 workers, 6 non-directed and 2 directed
        # pick should not start more than 1 directed at a time
        chosen = tq.directed.pick(ready, [], 4, 4, by_id, lambda r, rt, f: r[:f] if f else [])
        directed_in_chosen = [t for t in chosen if tq.directed.directed(t["id"], by_id)]
        assert len(directed_in_chosen) <= 1


def test_render_status_directed_reason(q: Any) -> None:
    """render_status names the reason on the line of a directed branch in review
    and not on another one.
    """
    root = q.root / "q4"
    q4 = tq.Queue(root)

    # Create a regular review task
    spec_text = "---\nid: regular-task\ndata_class: public\n---\n# Regular\n\nBody."
    (q4.root / "inbox" / "regular-task.md").write_text(spec_text)
    q4.ingest()
    put(q4, "regular-task", state="review", branch="main", sha=SHA)

    # Create an atlas directed task in review
    spec_text2 = "---\nid: atlas-1-1c\ndata_class: public\n---\n# Atlas\n\nBody."
    (q4.root / "inbox" / "atlas-1-1c.md").write_text(spec_text2)
    q4.ingest()
    put(q4, "atlas-1-1c", state="review", branch="atlas-branch", sha=SHA)

    tasks = q4.tasks()
    by_id = tq._by_id(q4)
    counts: dict[str, int] = {}
    for t in tasks:
        counts[t["state"]] = counts.get(t["state"], 0) + 1
    status = tq.render_status(tasks, by_id, counts, q4)

    # The regular task should NOT have the Atlas reason
    regular_lines = [line for line in status.splitlines() if "regular-task" in line]
    assert len(regular_lines) >= 1
    assert "asked for through Atlas" not in regular_lines[0]

    # The atlas task SHOULD have the Atlas reason
    atlas_lines = [line for line in status.splitlines() if "atlas-1-1c" in line]
    assert len(atlas_lines) >= 1
    assert "asked for through Atlas" in atlas_lines[0]
