"""The factory's own items get their review the same night, and leave room for the next ones."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import local_review
import work_items
import work_plan


def _branch(task_id: str, **extra: Any) -> dict[str, Any]:
    """A finished public branch that waits for a review."""
    task = {"id": task_id, "job": "code", "data_class": "public", "branch": f"local/{task_id}"}
    return task | {"state": "review", "sha": "a" * 40, "updated": "2027-01-02"} | extra


def test_an_item_goes_before_every_branch_a_frontier_model_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The item is the oldest and still comes first; the others keep their turns."""
    monkeypatch.setattr(local_review, "MAX_OPEN", 9)
    tasks = [_branch("bad"), _branch("good"), _branch("new")]
    tasks.append(_branch("item-note", work_item="item", updated="2026-01-01"))
    frontier = {"bad": {"verdict": "fix"}, "good": {"verdict": "as_is"}}
    order = local_review.candidates(tasks, frontier)
    assert order == ["item-note", "bad", "good", "new"]


def test_an_item_a_frontier_model_read_still_goes_first() -> None:
    """A verdict on the item's branch doesn't send it back into the turns."""
    tasks = [_branch("bad"), _branch("item-note", work_item="item", updated="2026-01-01")]
    frontier = {"bad": {"verdict": "fix"}, "item-note": {"verdict": "as_is"}}
    assert local_review.candidates(tasks, frontier)[0] == "item-note"


def _step(root: Path, monkeypatch: pytest.MonkeyPatch, decided: dict[str, tuple[str, str]]) -> Any:
    """Move made-up items one step on, each with the action given for it."""
    for name in decided:
        (root / "work" / name).mkdir(parents=True)
    monkeypatch.setattr(work_items, "facts", lambda folder, _by_id, _act: folder.name)
    monkeypatch.setattr(work_plan, "decide", lambda name: decided[name])
    monkeypatch.setattr(
        work_items, "next_specs", lambda folder, _action, _by_id: [(folder.name, "")]
    )
    monkeypatch.setattr(work_items, "chain", lambda folder, _by_id: [f"{folder.name}-note"])
    added: list[str] = []
    passed = work_items.advance(root, {}, True, "now", lambda item, _id, _spec: added.append(item))
    notes = {n: json.loads((root / "work" / n / "state.json").read_text())["note"] for n in decided}
    return added, passed, notes


def test_built_items_leave_their_place(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Three items that wait for a review or a merge don't hold up three new ones; a fourth waits."""
    waits = ("wait", "built; waits for a review")
    decided = {"a1": waits, "a2": waits, "a3": ("approve", "the review passed")}
    decided |= {f"b{n}": ("queue_slices", "queuing the tasks") for n in range(1, 5)}
    added, passed, notes = _step(tmp_path, monkeypatch, decided)
    assert [i for i in added if i.startswith("b")] == ["b1", "b2", "b3"]
    assert notes["b4"] == "waits for its turn"
    assert passed == ["a3-note"]


def test_items_still_building_keep_their_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A half-built item, a planned one and a fix each count."""
    decided = {
        "a1": ("wait", "1 of 2 tasks built"),
        "a2": ("ask_plan", "planning"),
        "a3": ("queue_fix", "fixing what the review found"),
        "b1": ("queue_slices", "queuing the tasks"),
    }
    added, _passed, notes = _step(tmp_path, monkeypatch, decided)
    assert "b1" not in added
    assert notes["b1"] == "waits for its turn"


def test_an_approved_item_is_passed_on_when_there_is_no_room(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A finished item behind three busy ones still reaches the integrator."""
    decided = {f"a{n}": ("wait", "0 of 2 tasks built") for n in range(1, 4)}
    decided["b1"] = ("approve", "the review passed")
    _added, passed, _notes = _step(tmp_path, monkeypatch, decided)
    assert passed == ["b1-note"]
