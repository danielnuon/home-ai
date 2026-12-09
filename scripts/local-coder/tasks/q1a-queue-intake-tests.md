---
id: q1a-queue-intake-tests
kind: tests
priority: 10
allowed_paths:
  - tests/aiplatform/test_local_queue.py
checks:
  - python -m pytest -q tests/aiplatform/test_local_queue.py
  - ruff check tests/aiplatform/test_local_queue.py
  - ruff format --check tests/aiplatform/test_local_queue.py
---
# Test the local task queue's intake, controls and status

## Goal
`scripts/local-coder/task_queue.py` is the persistent queue that runs local-agent tasks without a
Claude thread (decision 230). It is implemented; write the first half of its tests: spec intake,
control files and the status files. Do not change the module. A second task adds more tests to
the same file later, so keep the helpers below exactly as given.

## How to work
- Read only `scripts/local-coder/task_queue.py`, from its top down to the end of `render_status`.
  Do not read other files.
- Write the file in two parts (intake, then controls and status), running pytest after each.
  About 10 short tests in all.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
Create `tests/aiplatform/test_local_queue.py`, starting with exactly this:

```python
"""Tests for the local task queue (decision 230)."""

import importlib.util
import json
from pathlib import Path
from typing import Any

# ruff: noqa: E402
_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def spec(task_id: str, extra: str = "", title: str = "A task") -> str:
    """A minimal task spec with front matter."""
    return f"---\nid: {task_id}\n{extra}---\n# {title}\n\nBody.\n"


def queue_with(tmp_path: Path, **specs: str) -> Any:
    """A queue under tmp_path with these inbox specs (file stem -> text), ingested."""
    q = tq.Queue(tmp_path / "q")
    for stem, text in specs.items():
        (q.root / "inbox" / f"{stem}.md").write_text(text)
    q.ingest()
    return q
```

Then plain test functions with `-> None` and one-line docstrings, using pytest's `tmp_path`.
Python identifiers cannot hold `-`, so pass ids like `a`, `b` (keyword names) to `queue_with`.

Intake, cover:
- One spec is ingested: the inbox file is gone, `q.root / "tasks" / "a.md"` holds the text,
  and `q.load("a")` has `state == "pending"`, `attempts == 0`, `priority == 50`,
  `max_attempts == 2`, `depends_on == []` and `title == "A task"`.
- Front matter fields are read: `spec("b", "priority: 5\nmax_attempts: 3\ndepends_on: [a]\n")`
  gives priority 5, max_attempts 3 and `depends_on == ["a"]`; a single string
  `depends_on: a` also gives `["a"]`.
- A bad id (`spec("x", ...)` text with front matter `id: Bad Id`, i.e. write
  `"---\nid: Bad Id\n---\n# T\n"`) is refused: no task is made and the inbox file is renamed to
  `<stem>.refused`.
- A spec with no front matter uses the file stem as its id.
- Re-ingesting a spec for an id that is `blocked` replaces it: state back to `pending`,
  attempts 0, and `created` kept from the first version. (Set the state with
  `t = q.load("a"); t["state"] = "blocked"; t["attempts"] = 2; q.save(t, "test")`.)
- A spec for an id that is `running` stays in the inbox and the task is unchanged.

Controls and status, cover (a control is `(q.root / "control" / "a.done").touch()` then
`q.apply_controls()`):
- `done`, `block` and `cancel` set the states `done`, `blocked` and `cancelled`
  (`pytest.mark.parametrize`), and the control file is removed.
- `retry` on a blocked task with attempts 2 sets `pending` and attempts 0.
- A control file for an unknown id or an unknown verb (`a.explode`) is removed and changes
  nothing.
- A control file for a `running` task is kept until it is no longer running.
- `status.json` after two ingested tasks has `counts == {"pending": 2}`, and `STATUS.md`
  contains `"## Needs Claude"` and `"- nothing"`; after one task is set to `blocked` with
  `note = "agent ended LimitsExceeded"`, STATUS.md contains that note under Needs Claude.
- Each `save` appends one line to `events.jsonl` whose JSON has the task id and event.

## Do not
Change `task_queue.py` or any file other than the test file. Do not test `execute`, `verify`,
`publish` or `supervise`; the second task covers what can be tested offline.

## Done when
Every command under `checks` passes.
