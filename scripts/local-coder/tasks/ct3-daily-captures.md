---
id: ct3-daily-captures
kind: feature
risk: R2
priority: 8
steps: 60
minutes: 40
data_class: public
depends_on: [ct2-capture-specs]
gates: [done:ct1-list-captures]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_ct3_daily_captures.py
checks:
  - python -m pytest -q tests/aiplatform/test_ct3_daily_captures.py tests/aiplatform/test_ct2_capture_triage.py tests/aiplatform/test_local_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_ct3_daily_captures.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_ct3_daily_captures.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
  - pydoclint scripts/local-coder/task_queue.py
---
# Queue: start the capture job every day

## Goal
Call `capture_triage.run` (scripts/local-coder/capture_triage.py, already in your checkout) from the queue's supervisor.

In scripts/local-coder/task_queue.py:
1. `import capture_triage` with the other local imports.
2. A function `_daily_captures(q: Queue) -> None`: `ids = capture_triage.run(q.root, datetime.date.today())`; for each id, `q.log(f"queued {id}")`. Any `Exception` is caught (with a comment: a note job must never stop the queue) and logged as `f"capture job failed: {type(exc).__name__}"`, without the error's text, which can hold a note's name.
3. `supervise` gets a last keyword argument `daily: Callable[[], None] = lambda: None`, called where the occupancy sample is taken (at most once a minute), and never while `draining` is set. `main` passes `daily=lambda: _daily_captures(q)`. The module docstring's list of files names `captures.json`.

## Tests
Create tests/aiplatform/test_ct3_daily_captures.py.
Load the queue as tests/aiplatform/test_local_queue.py does.
- `supervise` with an empty queue calls `daily` once; with `draining` set by `update_check`, or with the default argument, nothing breaks and `daily` is not called while draining.
- A `daily` that puts a spec in the inbox: call `supervise` twice; the job runs in one of the two passes through the fake runner.
- `_daily_captures` with `capture_triage.run` patched to give two ids logs both. Patched to raise `OSError("secret-note.md")`: nothing is raised, and the log holds `OSError` and not `secret-note`.

## Read only these
- `sed -n 60,82p scripts/local-coder/task_queue.py`
- `sed -n '/^def _poll_update/,$p' scripts/local-coder/task_queue.py`
- `sed -n '/^def supervise/,/^def queue_code_update/p' scripts/local-coder/task_queue.py`
- `sed -n 1,33p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. Never edit a test_*contracts.py file, or a docstring or constant it pins. No network, no new packages, only made-up values. Never put a note's title, path or text, or a search query, in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
All checks pass.
