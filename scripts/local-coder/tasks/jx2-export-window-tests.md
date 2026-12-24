---
id: jx2-export-window-tests
kind: test
risk: R1
priority: 3
steps: 80
minutes: 45
data_class: public
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_jx1_export_window.py
checks:
  - python -m pytest -q tests/aiplatform/test_jx1_export_window.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_jx1_export_window.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_jx1_export_window.py
  - grep -q "^EXPORT_TASKS = 600" scripts/local-coder/task_queue.py
---
# Queue export: leave room under Brain's limit, and test the window properly

## Findings from review of jx1
- 800 tasks with full notes come to about 988 KB, too close to Brain's 1,000,000-byte limit.
- No test covers `superseded` or `cancelled` tasks, or `review` ranking above `pending` when the
  pending one is newer.
- `test_export_view_limits_tasks_and_keeps_counts` writes 806 files and takes over 10 seconds. Its
  counts check adds up its own numbers, not the exported ones.

## Read only these
- `grep -n "^def export_window" -A56 scripts/local-coder/task_queue.py`
- `grep -n "^EXPORT_TASKS" -A2 scripts/local-coder/task_queue.py`
- `grep -n "^def \|^# ---" tests/aiplatform/test_jx1_export_window.py`, then the two tests named here

## Do
1. task_queue.py: `EXPORT_TASKS = 600`. Change nothing else in this file.
2. Rewrite `test_export_view_limits_tasks_and_keeps_counts`: ingest one spec, load its task, and
   build the others in memory with `dict(task, id=..., state="done", updated=...)`. Write no other
   file. Use `tq.EXPORT_TASKS + 5` done tasks and one running task whose id sorts last. Pass a
   `counts` of `{"done": tq.EXPORT_TASKS + 5, "running": 1}`. Assert that `view["counts"]` equals
   it, that exactly `tq.EXPORT_TASKS` tasks are exported, and that the running one is among them.
3. Add tests for `export_window`:
   - limit 1, a `superseded` task updated later than a pending one: the pending one is kept; the
     same for `cancelled`;
   - limit 1, a pending task updated later than a review one: the review one is kept;
   - limit 2, three closed tasks, one each of `done`, `superseded` and `cancelled`, with different
     `updated` times: the two newest are kept, whatever their state;
   - limit 1, two running tasks where the older one comes first in the list: the newer is kept.

## Do not
Change the other tests.

## Done when
Every check above passes in /work. Change only the listed paths. Then submit.
