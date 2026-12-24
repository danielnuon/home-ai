"""Tests for adding a work item's task and reading the merge record."""

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

from tests.aiplatform.test_work_plan import CODE, plan

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


@pytest.fixture
def q(tmp_path: Path) -> Any:
    """An empty queue."""
    return tq.Queue(tmp_path / "q")


def ask(step: str) -> str:
    """The queue's own spec for a planner task."""
    text: str = tq.work_plan.planner_spec("idea-1", step, [("The request", "Count the notes")])
    return text


def last_event(q: Any) -> tuple[str, str]:
    """The newest event and its note."""
    event = json.loads((q.root / "events.jsonl").read_text().splitlines()[-1])
    return event["event"], event["note"]


def test_a_planner_task_knows_its_item_and_step(q: Any) -> None:
    """The queue sets both fields; the spec sets the rest."""
    q.add_work("idea-1", "idea-1-req", ask("requirements"))
    task = q.load("idea-1-req")
    assert (task["state"], task["job"], task["data_class"]) == ("pending", "plan", "internal")
    assert (task["work_item"], task["work_step"]) == ("idea-1", "requirements")
    assert task["title"] == "Write the requirements for one request"
    assert (q.root / "tasks" / "idea-1-req.md").read_text() == ask("requirements")
    assert last_event(q) == ("queued", "")
    q.add_work("idea-1", "idea-1-plan", ask("plan"))
    assert q.load("idea-1-plan")["work_step"] == "plan"


def test_a_known_id_is_left_alone(q: Any) -> None:
    """A second call changes neither the task nor its spec."""
    q.add_work("idea-1", "idea-1-req", ask("requirements"))
    task = q.load("idea-1-req") | {"state": "done"}
    q.save(task, "done")
    before = (q.root / "tasks" / "idea-1-req.json").read_text()
    q.add_work("idea-1", "idea-1-req", "other text")
    assert (q.root / "tasks" / "idea-1-req.json").read_text() == before
    assert (q.root / "tasks" / "idea-1-req.md").read_text() == ask("requirements")


def test_a_code_task_has_no_step(q: Any) -> None:
    """Each task the plan becomes waits for the one before it."""
    specs = tq.work_plan.slice_specs("idea-1", "# Count\n", plan(CODE))
    for task_id, text in specs:
        q.add_work("idea-1", task_id, text)
    tasks = [q.load(task_id) for task_id, _text in specs]
    assert [task["state"] for task in tasks] == ["pending"] * len(specs)
    assert {task["work_item"] for task in tasks} == {"idea-1"}
    assert all("work_step" not in task for task in tasks)
    assert tasks[1]["depends_on"] == [tasks[0]["id"]]


def test_a_refused_spec_blocks(q: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The item then parks instead of running a task that can't work."""
    seen: list[bool] = []

    def problems(_text: str, exists: Any) -> list[str]:
        seen.append(exists("src/not/there.py"))
        return ["no id", "x" * 400]

    monkeypatch.setattr(tq.spec_check, "problems", problems)
    q.add_work("idea-1", "idea-1-req", ask("requirements"))
    task = q.load("idea-1-req")
    assert task["state"] == "blocked"
    assert task["note"].startswith("spec check: no id; xxx")
    assert len(task["note"]) == 300
    assert last_event(q)[0] == "spec_refused"
    assert seen == [True]


def test_a_title_is_short(q: Any) -> None:
    """A spec from the inbox and a work item's spec get their title the same way."""
    long = "text\n#  Long " + "x" * 200 + "\n# Other\n"
    assert tq.spec_title(long, "an-id") == "Long " + "x" * 115
    assert tq.spec_title("no heading", "an-id") == "an-id"
    (q.root / "inbox" / "a.md").write_text("---\nid: a\ndata_class: public\n---\n# Hello\n")
    q.ingest()
    assert q.load("a")["title"] == "Hello"


def test_merged_ids_leaves_out_what_was_undone(tmp_path: Path) -> None:
    """A reverted merge is not on main."""
    rows = [{"item": "a", "reverted": False}, {"item": "b", "reverted": True}]
    (tmp_path / "ledger.json").write_text(json.dumps({"version": 1, "merges": rows}))
    assert tq.merged_ids(tmp_path) == ["a"]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        "null",
        "not JSON",
        "[" * 100_000,
        "{}",
        '{"merges": 5}',
        '{"merges": [7]}',
        '{"merges": [{"item": "a", "reverted": false}, {"item": "b"}]}',
        '{"merges": [{"reverted": false}]}',
    ],
)
def test_a_broken_record_merges_nothing(tmp_path: Path, text: str) -> None:
    """Half a record is not trusted either."""
    (tmp_path / "ledger.json").write_text(text)
    assert tq.merged_ids(tmp_path) == []


def test_no_record(tmp_path: Path) -> None:
    """Nothing merged yet, or something else has the record's name."""
    assert tq.merged_ids(tmp_path) == []
    (tmp_path / "ledger.json").mkdir()
    assert tq.merged_ids(tmp_path) == []


def test_a_new_branch_needs_a_new_approval(q: Any) -> None:
    """Neither a retry nor a new commit keeps an approval of the branch before."""
    q.add_work("idea-1", "idea-1-req", ask("requirements"))
    q.save(q.load("idea-1-req") | {"state": "review", "review": "approve"}, "approved")
    (q.root / "control" / "idea-1-req.retry").write_text("")
    q.apply_controls()
    task = q.load("idea-1-req")
    assert task["state"] == "pending"
    assert "review" not in task
    running = q.claim(task | {"job": "code", "review": "approve"})
    q.finish(running, {"ok": True, "branch": "local/x", "sha": "b" * 40})
    assert "review" not in q.load("idea-1-req")
