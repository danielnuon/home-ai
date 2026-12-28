"""Tests for withholding queue approvals when a matching record is linked or oversized."""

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


def _setup_approval(q: Any) -> None:
    """Build the item and get the approval set on the last branch."""
    built(q, ATLAS_ITEM, ATLAS_CHAIN, local_review=APPROVES)
    switch = q.root / "reviews.enabled"
    switch.write_text("")
    write_frontier(q, ATLAS_CHAIN[-1], "claude", SHA, "as_is")
    tq.step_items(q)


def test_symlink_frontier_withholds_approval(q: Any) -> None:
    """A symlink replacing the frontier file gives no approval."""
    _setup_approval(q)
    # Replace the frontier file with a symlink to a valid file in the same tmp_path
    frontier_path = q.root / tq.local_review.FRONTIER_FILE
    valid_file = q.root / "valid-frontier.txt"
    valid_line = json.dumps(
        {"id": ATLAS_CHAIN[-1], "verdict": "as_is", "reviewer": "claude", "sha": SHA}
    )
    valid_file.write_text(valid_line + "\n")
    frontier_path.unlink()
    frontier_path.symlink_to(valid_file)
    tq.step_items(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, None]


def test_hardlink_frontier_withholds_approval(q: Any) -> None:
    """A hard link to the frontier file gives no approval."""
    _setup_approval(q)
    # Replace frontier with a hard link to valid content, keeping both names
    frontier_path = q.root / tq.local_review.FRONTIER_FILE
    valid_file = q.root / "valid-frontier.txt"
    valid_line = json.dumps(
        {"id": ATLAS_CHAIN[-1], "verdict": "as_is", "reviewer": "claude", "sha": SHA}
    )
    valid_file.write_text(valid_line + "\n")
    frontier_path.unlink()
    frontier_path.hardlink_to(valid_file)
    assert frontier_path.exists()
    assert valid_file.exists()
    assert frontier_path.samefile(valid_file)
    assert frontier_path.stat().st_nlink == 2
    tq.step_items(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, None]


def test_sparse_file_withholds_approval(q: Any) -> None:
    """A sparse regular file (truncated to 8388609 bytes) gives no approval."""
    _setup_approval(q)
    frontier_path = q.root / tq.local_review.FRONTIER_FILE
    valid_line = json.dumps(
        {"id": ATLAS_CHAIN[-1], "verdict": "as_is", "reviewer": "claude", "sha": SHA}
    )
    frontier_path.write_text(valid_line + "\n")
    with open(frontier_path, "r+b") as f:
        f.truncate(8388609)
    assert frontier_path.stat().st_size == 8388609
    tq.step_items(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, None]


def test_oversized_file_withholds_approval(q: Any) -> None:
    """A file at the 8 MiB boundary gives no approval."""
    _setup_approval(q)
    frontier_path = q.root / tq.local_review.FRONTIER_FILE
    valid_line = json.dumps(
        {"id": ATLAS_CHAIN[-1], "verdict": "as_is", "reviewer": "claude", "sha": SHA}
    )
    # Write valid matching line, newline, then space padding for 8388609 bytes
    padding = " " * (8388609 - len(valid_line) - 1)
    frontier_path.write_text(valid_line + "\n" + padding)
    assert frontier_path.stat().st_size == 8388609
    tq.step_items(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, None]


def test_valid_single_link_control(q: Any) -> None:
    """A valid single-link frontier file allows approval."""
    _setup_approval(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, "approve"]
    # Replace with a valid single-link file (no symlink, no hard link issues)
    frontier_path = q.root / tq.local_review.FRONTIER_FILE
    valid_line = json.dumps(
        {"id": ATLAS_CHAIN[-1], "verdict": "as_is", "reviewer": "claude", "sha": SHA}
    )
    frontier_path.write_text(valid_line + "\n")
    tq.step_items(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, "approve"]


def test_symlink_frontier_no_approval_after_another_step(q: Any) -> None:
    """A symlink frontier gives no approval even after another step."""
    _setup_approval(q)
    # Replace the frontier file with a symlink to a valid file
    frontier_path = q.root / tq.local_review.FRONTIER_FILE
    valid_file = q.root / "valid-frontier.txt"
    valid_line = json.dumps(
        {"id": ATLAS_CHAIN[-1], "verdict": "as_is", "reviewer": "claude", "sha": SHA}
    )
    valid_file.write_text(valid_line + "\n")
    frontier_path.unlink()
    frontier_path.symlink_to(valid_file)
    tq.step_items(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, None]
    # Run another step to confirm
    tq.step_items(q)
    assert reviews(q, ATLAS_CHAIN) == [None, None, None, None]
