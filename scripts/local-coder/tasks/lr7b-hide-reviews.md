---
id: lr7b-hide-reviews
kind: feature
risk: R1
priority: 1
steps: 30
minutes: 25
data_class: public
depends_on: [lr7a-add-review]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lr7b_hide_reviews.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr7b_hide_reviews.py tests/aiplatform/test_local_queue_metrics.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lr7b_hide_reviews.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lr7b_hide_reviews.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: keep reviews out of Brain's export

## Goal
In scripts/local-coder/task_queue.py, leave review tasks and `local_review` events out of everything `export_view` builds: tasks, counts, events and hourly activity. Brain shows nothing new. This file is protected: an independent reviewer reads every line. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """from collections.abc import Callable
"""
new = """from collections.abc import Callable, Collection
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''def recent_events(path: Path, count: int = EXPORT_EVENTS) -> list[dict[str, str]]:
    """The last ``count`` events, newest first, read from the file's tail."""
'''
new = '''def recent_events(
    path: Path, count: int = EXPORT_EVENTS, hidden: Collection[str] = ()
) -> list[dict[str, str]]:
    """The last ``count`` events, newest first, read from the file's tail.

    Events of ``hidden`` tasks and ``local_review`` events are skipped before the cut.
    """
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """            lines = src.read().decode(errors="replace").splitlines()[-count:]
    except OSError:
        return []
    events = []
"""
new = """            lines = src.read().decode(errors="replace").splitlines()
    except OSError:
        return []
    events: list[dict[str, str]] = []
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        if isinstance(event, dict):
            keys = ("time", "id", "event")
"""
new = """        if len(events) == count:
            break
        if isinstance(event, dict) and not _about_review(event, hidden):
            keys = ("time", "id", "event")
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''def hourly_activity(path: Path, at: datetime.datetime) -> list[dict[str, Any]]:
    """Tasks started, finished and failed in each of the last 24 hours, oldest first."""
'''
new = '''def _about_review(event: dict[str, Any], hidden: Collection[str]) -> bool:
    """Whether an event belongs to an advisory review, which Brain does not show."""
    return event.get("id") in hidden or event.get("event") == "local_review"


def hourly_activity(
    path: Path, at: datetime.datetime, hidden: Collection[str] = ()
) -> list[dict[str, Any]]:
    """Tasks started, finished and failed in each of the last 24 hours, oldest first.

    Events of ``hidden`` tasks are not counted.
    """
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        if bucket is None:
            continue
"""
new = """        if bucket is None or _about_review(event, hidden):
            continue
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''    """Everything Brain's Local agents page shows, built from scratch from allowlisted fields."""
    return {
'''
new = '''    """Everything Brain's Local agents page shows, built from scratch from allowlisted fields.

    Advisory reviews are left out everywhere.
    """
    reviews = {t["id"]: t["state"] for t in tasks if t.get("job") == "review"}
    states = list(reviews.values())
    shown = {k: int(v) - states.count(k) for k, v in counts.items()}
    window = export_window([t for t in tasks if t["id"] not in reviews])
    events, at = q.root / "events.jsonl", datetime.datetime.now(datetime.UTC)
    return {
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        "counts": {clean(k, 16): int(v) for k, v in counts.items()},
"""
new = """        "counts": {clean(k, 16): v for k, v in shown.items() if v},
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        "tasks": [export_task(t, by_id, q) for t in export_window(tasks)],
"""
new = """        "tasks": [export_task(t, by_id, q) for t in window],
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        "events": recent_events(q.root / "events.jsonl"),
"""
new = """        "events": recent_events(events, hidden=reviews),
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        "activity": hourly_activity(q.root / "events.jsonl", datetime.datetime.now(datetime.UTC)),
"""
new = """        "activity": hourly_activity(events, at, hidden=reviews),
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
Create tests/aiplatform/test_lr7b_hide_reviews.py with exactly this:
```python
# FILE tests/aiplatform/test_lr7b_hide_reviews.py
"""Tests that Brain's export shows no reviews."""

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

SHA, BASE = "a" * 40, "b" * 40


def _review(q: Any) -> dict[str, Any]:
    """The review task the queue makes for ``a``."""
    task: dict[str, Any] = tq.new_task("rv-a", {"job": "review"}, None)
    task.update(reviews="a", review_sha=SHA, review_base=BASE, review_model="qwen3.6-27b")
    q.save(task, "queued")
    return task


def _view(q: Any) -> dict[str, Any]:
    """What Brain gets."""
    tasks = q.tasks()
    counts: dict[str, int] = {}
    for t in tasks:
        counts[t["state"]] = counts.get(t["state"], 0) + 1
    view: dict[str, Any] = tq.export_view(q, tasks, {t["id"]: t for t in tasks}, counts)
    return view


def _queue(tmp_path: Path) -> Any:
    """A queue with the code task ``a`` in review."""
    q = tq.Queue(tmp_path / "q")
    q.save(tq.new_task("a", {}, None) | {"state": "review"}, "review", "4 checks passed")
    return q


def test_reviews_and_their_findings_stay_out(tmp_path: Path) -> None:
    """No review task, no finding and no event about either is exported."""
    q = _queue(tmp_path)
    q.claim(_review(q))
    record = {"verdict": "changes", "findings": [{"why": "made-up finding"}]}
    q.save(q.load("a") | {"local_review": record}, "local_review")
    view = _view(q)
    text = json.dumps(view)
    for word in ("rv-a", "local_review", "review_sha", "review_base", "review_model", "made-up"):
        assert word not in text
    assert [t["id"] for t in view["tasks"]] == ["a"]
    assert view["counts"] == {"review": 1}
    assert [(e["id"], e["event"]) for e in view["events"]] == [("a", "review")]
    assert sum(hour["started"] for hour in view["activity"]) == 0


def test_many_reviews_do_not_push_out_other_events(tmp_path: Path) -> None:
    """The list of latest events skips reviews before it is cut."""
    q = _queue(tmp_path)
    for _ in range(tq.EXPORT_EVENTS + 5):
        _review(q)
    assert [e["id"] for e in _view(q)["events"]] == ["a"]


def test_without_reviews_the_view_is_as_before(tmp_path: Path) -> None:
    """Code tasks, their counts, their events and their activity are all there."""
    q = _queue(tmp_path)
    q.claim(tq.new_task("b", {}, None))
    view = _view(q)
    assert [t["id"] for t in view["tasks"]] == ["a", "b"]
    assert view["counts"] == {"review": 1, "running": 1}
    assert [(e["id"], e["event"]) for e in view["events"]] == [("b", "claimed"), ("a", "review")]
    assert view["events"][1]["note"] == "4 checks passed"
    assert sum(hour["started"] for hour in view["activity"]) == 1
```
Leave out the `# FILE` line.

## Read only these
- `grep -n "local_review\|review_job\|"review"" scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
