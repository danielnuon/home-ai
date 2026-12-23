---
id: sl1-short-lane
kind: feature
risk: R2
priority: 2
steps: 80
minutes: 45
data_class: public
gates: [done:ty1-queue-types]
depends_on: [su1b-drain-restart]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_sl1_short_lane.py
checks:
  - python -m pytest -q tests/aiplatform/test_sl1_short_lane.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_scheduling.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_sl1_short_lane.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_sl1_short_lane.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: keep one worker on short tasks while the other runs a long one

## Goal
When both workers take long tasks, nothing comes back for review for an hour or more. Make the supervisor keep at most one long task running while short ones are ready. Change only scripts/local-coder/task_queue.py: one constant, one pure function, and one line in `supervise`. This file is protected: an independent reviewer reads every line.

```python
LONG_MINUTES = 50
"""A task whose spec allows this many minutes or more counts as long."""
```

`choose(ready: list[Task], running: list[Task], free: int) -> list[Task]`: returns the tasks to claim now, in `ready` order (already sorted by priority), at most `free` of them. A task is long when `int(task.get("minutes", 0)) >= LONG_MINUTES`. Rule: when a long task is already running, or one has been chosen in this call, skip further long tasks if any short task is in `ready`; when no short task is ready, long tasks are chosen as usual. `free <= 0` returns []. Never changes its arguments.

In `supervise`, replace the slice `ready[: workers - len(running)]` with `choose(<that same list without the slice>, [q.load(i) for i in running], workers - len(running))`. If the claim line has a `[] if draining else ...` form, keep that form and replace only the slice inside it. Change nothing else in `supervise`.

Create tests/aiplatform/test_sl1_short_lane.py. Import the module as tests/aiplatform/test_local_queue_scheduling.py does. Tests for `choose`, using small dicts such as `{"id": "a", "minutes": 60}`:
- Two long and one short ready, nothing running, free 2: returns the first long and the short.
- One long running, ready long then short, free 1: returns the short.
- One long running, only long ready, free 1: returns that long.
- Two short ready, free 2: both, in order.
- free 0: []; the input lists are unchanged afterwards.
- A task with no `minutes` key counts as short.

## Read only these
- `sed -n '/^def supervise(/,/^def main/p' scripts/local-coder/task_queue.py`
- `sed -n 80,100p scripts/local-coder/task_queue.py`
- `sed -n 1,60p tests/aiplatform/test_local_queue_scheduling.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
