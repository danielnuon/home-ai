---
id: wp4-export-items
kind: feature
risk: R2
priority: 3
steps: 25
minutes: 20
data_class: public
depends_on: [wp3-item-reviews]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wp4_export_items.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp4_export_items.py tests/aiplatform/test_lr7b_hide_reviews.py tests/aiplatform/test_jx1_export_window.py tests/aiplatform/test_local_queue_metrics.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_wp4_export_items.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_wp4_export_items.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: export the work items for Brain

## Goal
Brain can't read the queue folder. In scripts/local-coder/task_queue.py, write `work.json` beside `queue.json`: what the Owner needs to read and approve a work item. The planner's own tasks stay out of `queue.json`. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """            export_status(self.export_dir, export_view(self, tasks, by_id, counts))
"""
new = """            export_status(self.export_dir, export_view(self, tasks, by_id, counts))
            work = {"version": 1, "updated": now(), "items": work_items.view(self.root)}
            export_status(self.export_dir, work, "work.json")
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    Advisory reviews are left out everywhere.
"""
new = """    Advisory reviews and the planner's own tasks are left out everywhere.
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    reviews = {t["id"]: t["state"] for t in tasks if t.get("job") == "review"}
    states = list(reviews.values())
"""
new = """    hidden = {t["id"]: t["state"] for t in tasks if t.get("job") == "review" or t.get("work_step")}
    states = list(hidden.values())
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """[t for t in tasks if t["id"] not in reviews])"""
new = """[t for t in tasks if t["id"] not in hidden])"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """recent_events(events, hidden=reviews)"""
new = """recent_events(events, hidden=hidden)"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """hourly_activity(events, at, hidden=reviews)"""
new = """hourly_activity(events, at, hidden=hidden)"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """def export_status(folder: Path, view: dict[str, Any]) -> bool:
    \"\"\"Write ``queue.json`` for Brain,"""
new = """def export_status(folder: Path, view: dict[str, Any], name: str = "queue.json") -> bool:
    \"\"\"Write ``name`` for Brain,"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """f".queue.json.{os.getpid()}"""
new = """f".{name}.{os.getpid()}"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """tmp.replace(folder / "queue.json")"""
new = """tmp.replace(folder / name)"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_wp4_export_items.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_wp4_export_items.py
"""Tests that Brain gets the work items, and nothing of the request or the planner."""

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from tests.aiplatform.test_work_plan import CODE, REQUIREMENTS, plan

ITEM = "idea-1"


@pytest.fixture
def q(tmp_path: Path) -> Any:
    """A queue with an export folder, whose one item waits for the Owner."""
    out = tmp_path / "export"
    out.mkdir()
    queue = tq.Queue(tmp_path / "q", out)
    folder = queue.root / tq.work_items.FOLDER / ITEM
    folder.mkdir(parents=True)
    (folder / tq.work_items.REQUEST).write_text("SECRET words")
    tq.step_items(queue)
    tq.work_items.store_answer(folder, "requirements", REQUIREMENTS)
    queue.save(queue.load(f"{ITEM}-req") | {"state": "done"}, "done", "SECRET note")
    tq.step_items(queue)
    queue.write_status()
    return queue


def exported(q: Any, name: str) -> Any:
    """One file as Brain reads it."""
    return json.loads((q.export_dir / name).read_text())


def test_brain_gets_what_the_owner_approves(q: Any) -> None:
    """The requirements with their digest, readable for Brain's group only."""
    work = exported(q, "work.json")
    assert (set(work), work["version"]) == ({"version", "updated", "items"}, 1)
    [item] = work["items"]
    assert set(item) == {"id", "state", "note", "updated", "requirements", "digest"}
    assert (item["id"], item["state"]) == (ITEM, "wait_owner")
    assert item["requirements"].startswith("# Count open notes\n")
    assert item["digest"] == hashlib.sha256(item["requirements"].encode()).hexdigest()
    assert (q.export_dir / "work.json").stat().st_mode & 0o777 == 0o640
    assert sorted(p.name for p in q.export_dir.iterdir()) == ["queue.json", "work.json"]


def test_the_request_and_the_planner_stay_out(q: Any) -> None:
    """Neither file has the request's words; the planner's task shows nowhere."""
    for name in ("work.json", "queue.json"):
        assert "SECRET" not in (q.export_dir / name).read_text()
    text = (q.export_dir / "queue.json").read_text()
    assert f"{ITEM}-req" not in text
    view = exported(q, "queue.json")
    assert (view["counts"], view["tasks"], view["events"]) == ({}, [], [])
    assert not any(value for hour in view["activity"] for value in counted(hour))


def counted(hour: dict[str, Any]) -> list[int]:
    """The numbers of one hour."""
    return [value for value in hour.values() if isinstance(value, int)]


def test_the_build_tasks_show(q: Any) -> None:
    """They are ordinary tasks, without the fields that tie them to the item."""
    [(task_id, spec), *_rest] = tq.work_plan.slice_specs(ITEM, "# Count\n", plan(CODE))
    q.add_work(ITEM, task_id, spec)
    view = exported(q, "queue.json")
    assert [task["id"] for task in view["tasks"]] == [task_id]
    assert view["counts"] == {"pending": 1}
    assert "work_item" not in view["tasks"][0] and "work_step" not in view["tasks"][0]


def test_no_items(tmp_path: Path) -> None:
    """Brain gets an empty list; without an export folder nothing is written."""
    tq.Queue(tmp_path / "a", None).write_status()
    tq.Queue(tmp_path / "a", tmp_path / "missing").write_status()
    assert not (tmp_path / "missing").exists()
    (tmp_path / "export").mkdir()
    queue = tq.Queue(tmp_path / "a", tmp_path / "export")
    queue.write_status()
    assert exported(queue, "work.json")["items"] == []


def test_a_fault_leaves_the_rest(q: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The queue's own file is written first, and the queue goes on."""

    def fail(_root: Path) -> list[Any]:
        raise RuntimeError("made up")

    monkeypatch.setattr(tq.work_items, "view", fail)
    before = (q.export_dir / "work.json").read_text()
    (q.export_dir / "queue.json").unlink()
    q.write_status()
    assert exported(q, "queue.json")["version"] == 1
    assert (q.export_dir / "work.json").read_text() == before
```

## Read only these
- `sed -n '/^def export_view(/,/^def last_json(/p' scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
