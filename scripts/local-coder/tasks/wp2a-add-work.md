---
id: wp2a-add-work
kind: feature
risk: R2
priority: 3
steps: 25
minutes: 20
data_class: public
depends_on: [wp1-plan-attempt]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wp2a_add_work.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp2a_add_work.py tests/aiplatform/test_wp1_plan_attempt.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_wp2a_add_work.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_wp2a_add_work.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: add a work item's task and read the merge record

## Goal
In scripts/local-coder/task_queue.py, add the small parts that a later task uses to move work items forward: `Queue.add_work`, `merged_ids` and `spec_title`. A retry now also drops an earlier approval. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """EXPORT_EVENTS = 40
"""
new = """LEDGER = "ledger.json"
\"\"\"The integrator's record of its merges, in the queue folder.\"\"\"
EXPORT_EVENTS = 40
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """            heading = re.search(r"^# (.+)$", text, re.MULTILINE)
            task["title"] = heading.group(1).strip()[:120] if heading else task_id
"""
new = """            task["title"] = spec_title(text, task_id)
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    def _maybe_load(self, task_id: str) -> Task | None:
"""
new = """    def add_work(self, item: str, task_id: str, spec: str) -> None:
        \"\"\"Queue one task of a work item; an id the queue already has is left alone.\"\"\"
        if self._maybe_load(task_id) is not None:
            return
        (self.root / "tasks" / f"{task_id}.md").write_text(spec)
        task = new_task(task_id, parse_front(spec), None)
        task.update(title=spec_title(spec, task_id), work_item=item)
        if task["job"] == "plan":
            task["work_step"] = "requirements" if task_id.endswith("-req") else "plan"
        found = spec_check.problems(spec, lambda _path: True)  # an earlier task may make the file
        if found:
            task.update(state="blocked", note=("spec check: " + "; ".join(found))[:300])
        self.save(task, "spec_refused" if found else "queued", task["note"])

    def _maybe_load(self, task_id: str) -> Task | None:
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """                task["replaced_by"] = []
            else:
"""
new = """                task["replaced_by"] = []
                task.pop("review", None)  # an approval was for the branch before this try
            else:
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """def new_task(task_id: str, meta: dict[str, Any], old: Task | None) -> Task:
"""
new = """def spec_title(text: str, task_id: str) -> str:
    \"\"\"A spec's first heading, or the id when it has none.\"\"\"
    heading = re.search(r"^# (.+)$", text, re.MULTILINE)
    return heading.group(1).strip()[:120] if heading else task_id


def merged_ids(root: Path) -> list[str]:
    \"\"\"The tasks the integrator merged and did not undo; empty when its record can't be read.\"\"\"
    try:
        merges = json.loads((root / LEDGER).read_text(encoding="utf-8"))["merges"]
        return [str(row["item"]) for row in merges if row["reverted"] is False]
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return []


def new_task(task_id: str, meta: dict[str, Any], old: Task | None) -> Task:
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
Create tests/aiplatform/test_wp2a_add_work.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_wp2a_add_work.py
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
```

## Read only these
- `sed -n '/^def new_task(/,/^def render_status(/p' scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
