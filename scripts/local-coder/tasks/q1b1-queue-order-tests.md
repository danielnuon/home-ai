---
id: q1b1-queue-order-tests
kind: tests
priority: 20
allowed_paths:
  - tests/aiplatform/test_local_queue_scheduling.py
checks:
  - python -m pytest -q tests/aiplatform/test_local_queue_scheduling.py
  - ruff check tests/aiplatform/test_local_queue_scheduling.py
  - ruff format --check tests/aiplatform/test_local_queue_scheduling.py
---
# Test the local task queue's ordering, dependencies and retries

## Goal
`scripts/local-coder/task_queue.py` is the queue that runs local-agent tasks without a Claude
thread (decision 230). Its intake is tested elsewhere. Write tests for task order,
dependencies and the retry and blocked rules. Do not change the module. A later task adds more
tests to this file, so keep the header below exactly as given.

## How to work
- In `task_queue.py` read only these, with `grep -n` then `sed -n`: `Queue.waiting_reason`,
  `Queue.eligible`, `Queue.base_for`, `Queue.claim`, `Queue.finish` and `new_task`. Do not read
  other files or the rest of the module; the file is long.
- About 8 short tests, written in one go, then run pytest.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
Create `tests/aiplatform/test_local_queue_scheduling.py` starting with exactly this:

```python
"""Tests for the local task queue's scheduling (decision 230)."""

import importlib.util
from pathlib import Path
from typing import Any

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def make(tmp_path: Path, **specs: str) -> Any:
    """A queue under tmp_path with one task per keyword (id -> extra front matter lines)."""
    q = tq.Queue(tmp_path / "q")
    for task_id, extra in specs.items():
        text = f"---\nid: {task_id}\n{extra}---\n# Task {task_id}\n"
        (q.root / "inbox" / f"{task_id}.md").write_text(text)
    q.ingest()
    return q


def set_state(q: Any, task_id: str, state: str, **fields: Any) -> None:
    """Set a task's state and any other fields, and save it."""
    task = q.load(task_id)
    task.update(state=state, **fields)
    q.save(task, "test")
```

Then plain test functions with `-> None` and one-line docstrings. Cover:
- `eligible()` orders by priority: `make(tmp_path, a="priority: 30\n", b="priority: 10\n")`
  gives ids `["b", "a"]`.
- A task whose dependency is pending is not eligible and `waiting_reason(task, by_id)` (with
  `by_id = {t["id"]: t for t in q.tasks()}`) contains `"a"`; after
  `set_state(q, "a", "review", branch="local/a")` it is eligible.
- An unknown dependency gives a reason containing `"unknown dependency"`.
- Two dependencies both in `review` keep the task waiting; the reason contains
  `"more than one"`.
- `base_for` gives `"refs/heads/local/a"` while `a` is in review with `branch="local/a"`, and
  `"origin/main"` once `a` is `done`.
- After `claim`, `finish` with `{"ok": False, "note": "agent ended LimitsExceeded"}` sets
  `pending` on attempt 1 of 2; a second claim and the same finish sets `blocked` and the note.
- `finish` with `{"ok": True, "branch": "local/a", "note": "3 checks passed"}` sets `review`
  and `branch == "local/a"`.
- After `claim`, `finish` with `{"ok": False, "infra": True, "note": "docker down"}` leaves
  `attempts == 0`, state `pending`, a `not_before` later than `tq.now()`, and `eligible()` is
  empty.

## Do not
Change `task_queue.py` or any other file. No real git, Docker or model calls.

## Done when
Every command under `checks` passes.
