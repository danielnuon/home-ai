"""Work items on disk: an item moves on from its files alone, and the Owner's word binds."""

import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import work_items as wi
import work_plan as wp

from tests.aiplatform.test_work_plan import CODE, DOCS, REQUIREMENTS, plan

NOW = "2026-01-02T03:04:05+00:00"
Tasks = dict[str, dict[str, Any]]


@pytest.fixture
def item(tmp_path: Path) -> Path:
    """One item with a request."""
    folder = tmp_path / "work" / "idea-1"
    folder.mkdir(parents=True)
    (folder / "request.md").write_text("Please count my SECRET notes")
    return folder


def go(item: Path, tasks: Tasks, act: bool = True) -> list[str]:
    """One pass; new tasks are recorded as pending."""

    def add(name: str, task_id: str, spec: str) -> None:
        assert task_id.startswith(name)
        tasks[task_id] = {"id": task_id, "state": "pending", "spec": spec}

    return wi.advance(item.parents[1], tasks, act, NOW, add)


def state(folder: Path) -> tuple[str, str]:
    """What Brain would show."""
    data = json.loads((folder / "state.json").read_text())
    return data["state"], data["note"]


def approve(item: Path) -> None:
    """The Owner approves what Brain shows."""
    digest = wi.view(item.parents[1])[0]["digest"]
    (item / "approved.json").write_text(json.dumps({"version": 1, "digest": digest}))


def built(item: Path) -> Tasks:
    """The item with every planned task in review."""
    tasks: Tasks = {f"idea-1-{s}": {"id": s, "state": "done"} for s in ("req", "plan")}
    wi.store_answer(item, "requirements", REQUIREMENTS)
    wi.store_answer(item, "plan", {"version": 1, "slices": plan(CODE, DOCS)})
    go(item, tasks)
    approve(item)
    go(item, tasks)
    for task_id in wi.chain(item, tasks):
        tasks[task_id] |= {"state": "review", "sha": "a" * 40}
    return tasks


def reviewed(task: dict[str, Any], verdict: str, blocks: bool | None) -> None:
    """Store a local review on a task."""
    why = {"file": "src/a.py", "line": 1, "severity": "blocking", "why": "wrong"}
    task["local_review"] = {
        "verdict": verdict,
        "blocks": blocks,
        "sha": "a" * 40,
        "findings": [why],
    }


def test_a_request_becomes_a_plan_only_with_the_owners_yes(item: Path) -> None:
    """Requirements, approval of exactly that text, then the plan, which never sees the request."""
    tasks: Tasks = {}
    assert go(item, tasks) == [] and list(tasks) == ["idea-1-req"]
    assert "SECRET" in tasks["idea-1-req"]["spec"]
    go(item, tasks)
    assert len(tasks) == 1 and state(item) == ("planning", "writing the requirements")
    wi.store_answer(item, "requirements", REQUIREMENTS)
    go(item, tasks)
    assert len(tasks) == 1 and state(item)[0] == "wait_owner"
    approve(item)
    (item / "requirements.md").write_text("# Something else\n")
    go(item, tasks)
    assert len(tasks) == 1
    wi.store_answer(item, "requirements", REQUIREMENTS)
    go(item, tasks)
    assert list(tasks) == ["idea-1-req", "idea-1-plan"]
    assert "SECRET" not in tasks["idea-1-plan"]["spec"]
    assert "Count open notes" in tasks["idea-1-plan"]["spec"]


@pytest.mark.parametrize(
    "text",
    ["", "{}", '{"version": 1, "digest": null}', '{"version": 1, "digest": "' + "0" * 64 + '"}'],
)
def test_only_a_matching_approval_counts(item: Path, text: str) -> None:
    """A broken approval or one for other text is no approval."""
    wi.store_answer(item, "requirements", REQUIREMENTS)
    (item / "approved.json").write_text(text)
    assert wi.approved(item) is False


def test_an_item_is_reviewed_fixed_and_merged_as_one_branch(item: Path) -> None:
    """Findings add a task at the end; the last branch is approved and closes them all."""
    tasks = built(item)
    root = item.parents[1]
    ids = ["idea-1-1i", "idea-1-1t", "idea-1-1c", "idea-1-2", "idea-1-note"]
    assert wi.chain(item, tasks) == ids
    assert wi.not_reviewed_alone(root, tasks) == set(ids[:-1])
    reviewed(tasks["idea-1-note"], "approve", True)  # contradictory: it blocks
    assert go(item, tasks) == []
    assert "- src/a.py:1: wrong" in tasks["idea-1-fix1"]["spec"]
    assert wi.not_reviewed_alone(root, tasks) == {*ids, "idea-1-fix1"}
    tasks["idea-1-fix1"] |= {"state": "review", "sha": "b" * 40}
    reviewed(tasks["idea-1-fix1"], "approve", False)
    assert go(item, tasks) == [] and state(item)[0] == "review"  # that review saw another commit
    tasks["idea-1-fix1"]["sha"] = "a" * 40
    assert go(item, tasks, act=False) == []
    assert go(item, tasks) == ["idea-1-fix1"]
    assert wi.merged_with(root, ["idea-1-note", "other"], tasks) == ["idea-1-note"]
    assert wi.merged_with(root, ["idea-1-fix1"], tasks) == ["idea-1-fix1", *ids]
    for task in tasks.values():
        task["state"] = "done"
    assert go(item, tasks) == [] and state(item) == ("merged", "merged")


def test_a_failed_ci_run_comes_back_as_a_fix(item: Path) -> None:
    """An approved branch whose CI fails gets a fix task; a file about another commit does not."""
    tasks = built(item)
    reviewed(tasks["idea-1-note"], "approve", False)

    def failed(sha: str, *jobs: object) -> None:
        (item / "ci.json").write_text(json.dumps({"version": 1, "sha": sha, "jobs": jobs}))

    failed("b" * 40, "test")
    assert go(item, tasks) == ["idea-1-note"]
    failed("a" * 40, "test", 3)
    assert go(item, tasks) == ["idea-1-note"]
    failed("a" * 40, "test", "CodeQL")
    assert go(item, tasks) == [] and state(item)[0] == "parked"
    failed("a" * 40, "test")
    assert go(item, tasks) == [] and state(item) == ("building", "fixing what CI found")
    assert "CI's `test` job failed" in tasks["idea-1-fix1"]["spec"]


def test_a_split_task_counts_as_its_parts(item: Path) -> None:
    """The item waits for the replacements of a superseded task."""
    tasks = built(item)
    tasks["idea-1-1c"] |= {"state": "superseded", "replaced_by": ["x1", "x2"]}
    tasks["x1"] = {"state": "review"}
    tasks["x2"] = {"state": "running"}
    assert wi.task_states(["idea-1-1c"], tasks) == ("review", "running")
    go(item, tasks)
    assert state(item) == ("building", "5 of 6 tasks built")
    tasks["x2"] = {"state": "superseded", "replaced_by": ["x1", "idea-1-1c"]}
    assert wi.task_states(["idea-1-1c"], tasks) == ("review",)
    tasks["x2"] = {"state": "superseded"}
    assert wi.task_states(["idea-1-1c"], tasks) == ("review", "blocked")
    assert wi.task_states(["idea-1-1c", "unknown"], tasks) == ()


def test_a_cancelled_item_stops(item: Path) -> None:
    """Even a dangling link cancels, and what waits or could merge is named."""
    tasks = built(item)
    tasks["idea-1-1c"]["state"] = "running"
    tasks["idea-1-2"]["state"] = "pending"
    reviewed(tasks["idea-1-note"], "approve", False)
    (item / "cancelled.json").symlink_to("/nowhere")
    assert go(item, tasks) == [] and state(item) == ("cancelled", "cancelled")
    assert wi.to_cancel(item.parents[1], tasks) == [
        "idea-1-1i", "idea-1-1t", "idea-1-2", "idea-1-note",
    ]  # fmt: skip


def test_unusable_requests_and_folders(item: Path) -> None:
    """A blank, long or linked request parks its item; the others go on."""
    root = item.parents[1]
    for name, text in (("a-blank", " \n"), ("b-long", "x" * 16_001)):
        (root / "work" / name).mkdir()
        (root / "work" / name / "request.md").write_text(text)
    (root / "work" / "c-link").mkdir()
    (root / "work" / "c-link" / "request.md").symlink_to(item / "request.md")
    (root / "work" / "Bad_Name").mkdir()
    (root / "work" / "d-link").symlink_to(item)
    tasks: Tasks = {}
    go(item, tasks)
    assert [p.name for p in wi.items(root)] == ["a-blank", "b-long", "c-link", "idea-1"]
    assert list(tasks) == ["idea-1-req"]
    assert {state(p)[0] for p in wi.items(root)[:3]} == {"parked"}


def test_three_items_at_a_time(tmp_path: Path) -> None:
    """A fourth item waits; one that already started keeps its place."""
    for n in range(4):
        folder = tmp_path / "work" / f"i{n}"
        folder.mkdir(parents=True)
        (folder / "request.md").write_text("x")
    tasks: Tasks = {"i3-req": {"state": "pending"}}
    go(folder, tasks)
    assert set(tasks) == {"i0-req", "i1-req", "i2-req", "i3-req"}
    del tasks["i3-req"]
    go(folder, tasks)
    assert "i3-req" not in tasks and state(folder) == ("planning", "waits for its turn")


def test_files_are_read_safely(tmp_path: Path) -> None:
    """No links, pipes, folders, huge files or broken text; writes replace in one step."""
    path = tmp_path / "a"
    assert wi.read_file(path) is None
    wi.write_file(path, "é")
    assert wi.read_file(path) == "é" and os.listdir(tmp_path) == ["a"]
    (tmp_path / "link").symlink_to(path)
    os.mkfifo(tmp_path / "pipe")
    (tmp_path / "bad").write_bytes(b"\xff")
    (tmp_path / "big").write_bytes(b"x" * (wi.MAX_BYTES + 1))
    (tmp_path / "full").write_bytes(b"x" * wi.MAX_BYTES)
    assert [wi.read_file(tmp_path / n) for n in ("link", "pipe", "bad", "big", ".")] == [None] * 5
    assert len(wi.read_file(tmp_path / "full") or "") == wi.MAX_BYTES


def test_brain_sees_state_and_requirements_only(item: Path) -> None:
    """The view has no request text, and an unchanged state is not rewritten."""
    root = item.parents[1]
    assert wi.view(root) == []
    built(item)
    (row,) = wi.view(root)
    assert set(row) == {"id", "state", "note", "updated", "requirements", "digest"}
    assert "SECRET" not in json.dumps(row) and row["requirements"].startswith("# Count")
    assert wi.record_state(item, "park", "x", NOW) and not wi.record_state(item, "park", "x", "y")
    (item / "state.json").write_text("[]")
    assert wi.view(root) == []


def test_the_reviewer_gets_the_requirements_and_the_interfaces(item: Path) -> None:
    """The brief covers the item, not just its last task."""
    built(item)
    brief = wi.review_brief(item)
    assert brief.startswith("# Count open notes\n\n## Problem")
    assert f"## Slice 1: Count\n\n- {CODE['file']}\n- {CODE['test_file']}\n\n```python\n" in brief
    assert brief.endswith(f"## Slice 2: Say so\n\n- {DOCS['file']}\n")


def test_unknown_steps_are_refused(item: Path) -> None:
    """Only the two planner answers can be stored, and other actions add nothing."""
    with pytest.raises(ValueError):
        wi.store_answer(item, "code", {})
    assert wi.next_specs(item, "wait", {}) == []
    assert set(wi.STATES) == set(wp.ACTIONS)
