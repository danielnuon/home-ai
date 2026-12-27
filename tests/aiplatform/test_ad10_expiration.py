"""Tests for Atlas approval expiration when the advance result is empty."""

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

ATLAS_ITEM = "atlas-1"
ATLAS_CHAIN = [f"{ATLAS_ITEM}-{end}" for end in ("1i", "1t", "1c", "note")]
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


def reviews(q: Any, chain: list[str]) -> list[Any]:
    """What the integrator would read on each branch."""
    return [q.load(task_id).get("review") for task_id in chain]


def write_frontier(q: Any, id_val: str, reviewer: str, sha_val: str, verdict: str) -> None:
    """Write a frontier-reviews.jsonl line."""
    line = json.dumps({"id": id_val, "verdict": verdict, "reviewer": reviewer, "sha": sha_val})
    frontier_path = q.root / tq.local_review.FRONTIER_FILE
    frontier_path.write_text(line + "\n")


def _setup_approval(q: Any) -> None:
    """Build the item and get the approval set on the last branch."""
    built(q, ATLAS_ITEM, ATLAS_CHAIN, local_review=APPROVES)
    switch = q.root / "reviews.enabled"
    switch.write_text("")
    write_frontier(q, ATLAS_CHAIN[-1], "claude", SHA, "as_is")
    tq.step_items(q)


def test_expired_approval_when_advance_empty(q: Any) -> None:
    """When advance returns empty and the verdict file is gone, the approval is removed.
    The task state stays review because nothing else changes its state.
    """
    _setup_approval(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, "approve"]
    # Remove the verdict file and monkeypatch advance to return empty
    frontier_path = q.root / tq.local_review.FRONTIER_FILE
    frontier_path.unlink()
    original_advance = wi.advance
    wi.advance = lambda *a, **k: []
    try:
        tq.step_items(q)
    finally:
        wi.advance = original_advance
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, None]
    assert q.load(ATLAS_CHAIN[-1])["state"] == "review"


def test_newer_valid_fix_verdict(q: Any) -> None:
    """A newer frontier line with a fix verdict removes the existing approval."""
    _setup_approval(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, "approve"]
    # Write a fix verdict with the same sha
    write_frontier(q, ATLAS_CHAIN[-1], "claude", SHA, "fix")
    tq.step_items(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, None]


def test_verdict_for_different_sha(q: Any) -> None:
    """A verdict with a different sha does not approve; the existing approval is removed."""
    _setup_approval(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, "approve"]
    # Write an as_is verdict with a different sha
    write_frontier(q, ATLAS_CHAIN[-1], "claude", "b" * 40, "as_is")
    tq.step_items(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, None]


def test_decision_switch_turns_off_after_approval(q: Any) -> None:
    """Removing the reviews.enabled file after an approval removes the approval."""
    _setup_approval(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, "approve"]
    # Turn off the decision switch
    switch = q.root / "reviews.enabled"
    switch.unlink()
    tq.step_items(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, None]


def test_removal_persisted_via_load(q: Any) -> None:
    """Prove the approval removal is persisted by reloading through Queue.load."""
    _setup_approval(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, "approve"]
    # Turn off the decision switch and run step_items
    switch = q.root / "reviews.enabled"
    switch.unlink()
    tq.step_items(q)
    # Reload from disk to prove persistence
    task = q.load(ATLAS_CHAIN[-1])
    assert task.get("review") is None
    assert q.load(ATLAS_CHAIN[-1]).get("review") is None
