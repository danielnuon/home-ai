---
id: jx1-export-window
kind: fix
risk: R1
priority: 1
steps: 90
minutes: 50
data_class: public
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_jx1_export_window.py
checks:
  - python -m pytest -q tests/aiplatform/test_jx1_export_window.py tests/control_center/test_local_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_jx1_export_window.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_jx1_export_window.py
---
# Queue: export the tasks that matter, not all of them

## Finding
The queue now has more than 1,000 tasks. Brain reads at most the first 1,000, in id order, so tasks
whose ids come late in the alphabet are missing from Jobs, even while they run. Brain also refuses
an export over 1,000,000 bytes, and then Jobs shows nothing.

## Read only these
- `grep -n "^EXPORT_EVENTS" -A8 scripts/local-coder/task_queue.py` (the export's constants)
- `grep -n "^def export_view" -A14 scripts/local-coder/task_queue.py`
- `sed -n 1,45p tests/aiplatform/test_queue_worker_number.py` (how a test loads the module and
  builds a queue)

## Do
1. task_queue.py: add the constant `EXPORT_TASKS = 800` next to `EXPORT_EVENTS`, with a line saying
   that Brain reads at most 1,000 tasks and 1,000,000 bytes.
2. Add `export_window(tasks: list[Task], limit: int = EXPORT_TASKS) -> list[Task]` just above
   `export_view`, with a docstring. A task is closed when its state is `done`, `superseded` or
   `cancelled`; any other state is open. Rank the tasks:
   - first the open ones: `running`, then `blocked`, then `review`, then every other open state;
     within one state, the newest `updated` first;
   - then the closed ones, the newest `updated` first.
   Keep the first `limit`, and return them in the order they had in `tasks`. A missing or None
   `updated` counts as the oldest. Do not change the input list or the tasks.
3. In `export_view`, export `export_window(tasks)` instead of `tasks`. `counts` and `by_id` stay as
   they are: `by_id` must still hold every task, so the waiting reasons stay right.

## Edge cases (as tests, in the new file; plain dicts are enough for `export_window`)
- fewer tasks than the limit: all of them, in the same order;
- limit 3 with one running task whose id sorts last and five done ones: the running one is kept,
  with the two newest done ones, in the input's order;
- limit 1 with a pending, a review, a blocked and a running task: the running one; without it, the
  blocked one; without that, the review one;
- more open tasks than the limit: no closed task is kept, even one updated later;
- `updated` missing or None: dropped before a task that has one, and nothing raises;
- the input list is unchanged afterwards;
- `export_view` on a real queue with `EXPORT_TASKS`+5 done tasks plus one running task whose id
  sorts last: at most `EXPORT_TASKS` tasks, the running one among them, and the exported `counts`
  still count every task. Build the task dicts in memory and pass them in; do not write 800 files.

## Do not
Change `export_task`, `status.json`, `STATUS.md`, or any existing test.

## Done when
Every check above passes in /work. Change only the listed paths. Then submit.
