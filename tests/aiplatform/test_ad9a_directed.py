"""Tests for which queue work came through Atlas and when it may merge (directed.py)."""

import sys
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import directed  # noqa: E402 (found through the path above)

ATLAS = "atlas-1-1c"
SHA = "a" * 40


def tasks(**states: Any) -> dict[str, dict[str, Any]]:
    """Records by id, from ``name=(state, depends_on, replaced_by)``; ``atlas`` is the Atlas one."""
    found = {}
    for name, (state, needs, parts) in states.items():
        task_id = ATLAS if name == "atlas" else name
        found[task_id] = {
            "id": task_id,
            "state": state,
            "depends_on": needs,
            "replaced_by": parts,
        }
    return found


@pytest.mark.parametrize(
    ("task_id", "expected"),
    [(ATLAS, True), ("atlas-", True), ("ob2", False), ("x-atlas-1", False), ("atlas", False)],
)
def test_the_id_alone_decides_without_a_record(task_id: str, expected: bool) -> None:
    """The id alone decides without a record."""
    assert directed.directed(task_id, {}) is expected
    assert directed.directed(task_id, {task_id: {"id": task_id}}) is expected


@pytest.mark.parametrize(
    ("work_item", "expected"), [("atlas-1", True), ("x-atlas-1", False), ("", False), (None, False)]
)
def test_the_work_item_counts_whatever_the_id(work_item: str | None, expected: bool) -> None:
    """The work item counts whatever the id."""
    assert directed.directed("fx", {"fx": {"id": "fx", "work_item": work_item}}) is expected


@pytest.mark.parametrize("state", ["pending", "running", "review", "blocked", "cancelled"])
def test_a_task_on_unmerged_atlas_work_is_directed(state: str) -> None:
    """A task on unmerged Atlas work is directed."""
    by_id = tasks(atlas=(state, [], []), fx=("review", [ATLAS], []), far=("review", ["fx"], []))
    assert directed.directed("fx", by_id)
    assert directed.directed("far", by_id)


def test_a_dependency_the_queue_no_longer_knows_counts_by_its_id() -> None:
    """A dependency the queue no longer knows counts by its id."""
    by_id = tasks(fx=("review", ["ob1", ATLAS], []), other=("review", ["ob1"], []))
    assert directed.directed("fx", by_id)
    assert not directed.directed("other", by_id)


def test_merged_atlas_work_no_longer_counts() -> None:
    """Merged Atlas work no longer counts."""
    by_id = tasks(atlas=("done", [], []), fx=("review", [ATLAS], []), far=("review", ["fx"], []))
    assert not directed.directed("fx", by_id)
    assert not directed.directed("far", by_id)
    assert directed.directed(ATLAS, by_id)


def test_a_done_step_between_ends_the_chain() -> None:
    """A done step between ends the chain."""
    by_id = tasks(atlas=("review", [], []), mid=("done", [ATLAS], []), fx=("review", ["mid"], []))
    assert not directed.directed("fx", by_id)


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ("review", "review", True),
        ("done", "review", True),
        ("review", "done", True),
        ("done", "done", False),
    ],
)
def test_replacements_count_in_place_of_a_split_one(
    first: str, second: str, expected: bool
) -> None:
    """Replacements count in place of a split one."""
    by_id = tasks(
        atlas=("superseded", [], ["p1", "p2"]),
        p1=(first, [], []),
        p2=(second, [], []),
        fx=("review", [ATLAS], []),
    )
    assert directed.directed("fx", by_id) is expected


@pytest.mark.parametrize(("state", "expected"), [("review", True), ("done", False)])
def test_a_replacement_that_was_split_again(state: str, expected: bool) -> None:
    """A replacement that was split again."""
    by_id = tasks(
        atlas=("superseded", [], ["p1"]),
        p1=("superseded", [], ["q1"]),
        q1=(state, [], []),
        fx=("review", [ATLAS], []),
    )
    assert directed.directed("fx", by_id) is expected


def test_a_split_one_without_replacements_still_counts() -> None:
    """A split one without replacements still counts."""
    by_id = tasks(atlas=("superseded", [], []), fx=("review", [ATLAS], []))
    assert directed.directed("fx", by_id)


def test_the_parts_of_a_split_keep_its_origin() -> None:
    """The parts of a split keep its origin."""
    by_id = tasks(
        atlas=("superseded", [], ["p1", "p2"]),
        p1=("done", [], []),
        p2=("review", [], []),
        after=("pending", ["p2"], []),
        other=("superseded", [], ["o1"]),
        o1=("review", [], []),
    )
    assert directed.directed("p2", by_id)
    assert directed.directed("after", by_id)
    assert not directed.directed("o1", by_id)


@pytest.mark.parametrize("dependency", ["done", "superseded"])
def test_a_branch_built_on_atlas_work_stays_directed(dependency: str) -> None:
    """It still holds the first version's commits when another version was merged."""
    parts = ["p1"] if dependency == "superseded" else []
    by_id = tasks(
        atlas=(dependency, [], parts),
        p1=("done", [], []),
        fx=("review", [ATLAS], []),
        far=("pending", ["fx"], []),
    )
    assert not directed.directed("fx", by_id)
    by_id["fx"]["from_atlas"] = True
    assert directed.directed("fx", by_id)
    assert directed.directed("far", by_id)
    by_id["fx"]["state"] = "done"
    assert not directed.directed("far", by_id)


@pytest.mark.parametrize("note", [False, None])
def test_the_queues_note_can_say_no(note: bool | None) -> None:
    """A branch built on main only is ordinary work."""
    assert not directed.directed("fx", {"fx": {"id": "fx", "from_atlas": note}})


def test_cycles_end() -> None:
    """Cycles end."""
    by_id = tasks(
        a=("review", ["b"], []),
        b=("review", ["a"], []),
        c=("superseded", [], ["d"]),
        d=("superseded", [], ["c"]),
        e=("review", ["c"], []),
    )
    for task_id in by_id:
        assert not directed.directed(task_id, by_id)


def test_missing_and_none_lists_are_empty() -> None:
    """Missing and none lists are empty."""
    by_id = tasks(fx=("review", None, None), after=("review", ["fx", "bare"], None))
    by_id["bare"] = {"id": "bare", "state": "superseded", "replaced_by": None}
    assert not directed.directed("fx", by_id)
    assert not directed.directed("after", by_id)


def check(record: Any, sha: Any = SHA) -> str:
    """The answer for a finished Atlas task at ``sha`` with this verdict record."""
    task = {"id": ATLAS, "state": "review", "sha": sha}
    return directed.missing_check(task, {ATLAS: task}, {ATLAS: record})


def verdict(**changes: Any) -> dict[str, Any]:
    """A record that approves :data:`SHA`, with ``changes``."""
    return {"id": ATLAS, "verdict": "as_is", "reviewer": "claude", "sha": SHA, **changes}


def test_other_work_needs_no_verdict_here() -> None:
    """Other work needs no verdict here."""
    task = {"id": "ob2", "state": "review", "sha": SHA}
    assert not directed.missing_check(task, {"ob2": task}, {})


@pytest.mark.parametrize("reviewer", ["claude", "codex"])
def test_claude_or_codex_can_approve_this_commit(reviewer: str) -> None:
    """Claude or Codex can approve this commit."""
    assert not check(verdict(reviewer=reviewer))


@pytest.mark.parametrize(
    "changes",
    [
        {"verdict": "fix"},
        {"verdict": "rejected"},
        {"verdict": None},
        {"sha": "b" * 40},
        {"sha": SHA[:8]},
        {"sha": None},
        {"sha": ""},
        {"reviewer": None},
        {"reviewer": "local"},
        {"reviewer": "claude-second"},
        {"reviewer": ["claude"]},
    ],
)
def test_any_other_verdict_waits(changes: dict[str, Any]) -> None:
    """Any other verdict waits."""
    assert check(verdict(**changes)) == directed.WAITS


@pytest.mark.parametrize("record", [None, {}, "as_is"])
def test_an_unreadable_record_waits(record: Any) -> None:
    """An unreadable record waits."""
    assert check(record) == directed.WAITS


@pytest.mark.parametrize("sha", [None, "", 7])
def test_a_missing_commit_never_matches(sha: Any) -> None:
    """A missing commit never matches."""
    assert check(verdict(sha=sha), sha) == directed.WAITS


def test_a_verdict_for_another_task_does_not_count() -> None:
    """A verdict for another task does not count."""
    by_id = tasks(atlas=("review", [], []), fx=("review", [ATLAS], []))
    fix = {**by_id["fx"], "sha": SHA}
    assert directed.missing_check(fix, by_id, {ATLAS: verdict()}) == directed.WAITS
    assert not directed.missing_check(fix, by_id, {"fx": verdict(id="fx")})
