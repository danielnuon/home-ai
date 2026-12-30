"""Tests for withdrawing approvals when evidence stops matching."""

import importlib
import json
from pathlib import Path
from typing import Any

import pytest

ex = importlib.import_module("tests.aiplatform.test_wp2_step_items")

ITEM = ex.ITEM
CHAIN = ex.CHAIN
SHA = ex.SHA
APPROVES = ex.APPROVES
tq = ex.tq
wi = ex.wi


@pytest.fixture
def q(tmp_path: Path) -> Any:
    """A queue with one new request."""
    queue = ex.tq.Queue(tmp_path / "q")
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


def reviews(q: Any) -> list[Any]:
    """What the integrator would read on each branch."""
    return [q.load(task_id).get("review") for task_id in CHAIN]


def built(q: Any, **last: Any) -> None:
    """Take the item to four finished branches; ``last`` goes on the last of them."""
    tq.step_items(q)
    answer(q, "requirements", "req", ex.REQUIREMENTS)
    tq.step_items(q)
    approve(q)
    tq.step_items(q)
    answer(q, "plan", "plan", {"version": 1, "slices": ex.plan(ex.CODE)})
    tq.step_items(q)
    for task_id in CHAIN:
        put(q, task_id, state="review", sha=SHA, risk="R1")
    put(q, CHAIN[-1], **last)


def test_initial_approval_with_opt_in(q: Any) -> None:
    """The last task is approved when the Owner enables local review."""
    built(q, local_review=APPROVES | {"probes": 0})
    (q.root / tq.DECIDE).write_text("")
    tq.step_items(q)
    assert reviews(q) == [None, None, None, "approve"]


def test_sha_mismatch_withdraws_approval(q: Any) -> None:
    """Changing the task sha after approval causes withdrawal on the next pass."""
    built(q, local_review=APPROVES | {"probes": 0})
    (q.root / tq.DECIDE).write_text("")
    tq.step_items(q)
    assert reviews(q) == [None, None, None, "approve"]
    put(q, CHAIN[-1], sha="b" * 40)
    tq.step_items(q)
    assert reviews(q) == [None, None, None, None]


def test_corrected_review_with_sha_mismatch_still_withdraws(q: Any) -> None:
    """A corrected review with probes=1 but no matching sha is also withdrawn."""
    built(q, local_review=APPROVES | {"probes": 0})
    (q.root / tq.DECIDE).write_text("")
    tq.step_items(q)
    assert reviews(q) == [None, None, None, "approve"]
    put(q, CHAIN[-1], sha="b" * 40)
    put(q, CHAIN[-1], local_review=APPROVES | {"probes": 1})
    tq.step_items(q)
    assert reviews(q) == [None, None, None, None]
    tq.step_items(q)
    assert reviews(q) == [None, None, None, None]
