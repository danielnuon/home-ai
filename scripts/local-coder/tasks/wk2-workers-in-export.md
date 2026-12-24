---
id: wk2-workers-in-export
kind: fix
risk: R1
priority: 5
steps: 60
minutes: 45
data_class: public
depends_on:
  - jx2-export-window-tests
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wk2_workers_in_export.py
checks:
  - python -m pytest -q tests/aiplatform/test_wk2_workers_in_export.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_wk2_workers_in_export.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_wk2_workers_in_export.py
---
# Queue export: say how many jobs run at once

## Goal
Brain's Jobs page works out the time left from the number of workers, and shows one agent for each.
It reads `workers` from the export and assumes 2 when it is missing. The queue must report it.

## Read only these
- `grep -n "^class Queue:" -A24 scripts/local-coder/task_queue.py`
- `grep -n "^def export_view" -A16 scripts/local-coder/task_queue.py`
- `grep -n "^def supervise" -A14 scripts/local-coder/task_queue.py`
- `grep -n "^def \|^import\|^from\|^tq" tests/aiplatform/test_jx1_export_window.py`, for how a test
  loads the queue and ingests a spec

## Do
1. In `Queue.__init__`, after `self.export_dir = export_dir`, add `self.workers: int | None = None`
   with the comment `# jobs at once; None until a supervisor starts`.
2. In `supervise`, make `q.workers = workers` the first statement, before `q.recover()`.
3. In `export_view`, after `"updated": now(),` add nothing to the literal; build the dict as `view`,
   then `if q.workers is not None: view["workers"] = q.workers`, then `return view`.
4. Tests in the new file:
   - a new `Queue` exports no `workers` key;
   - after `q.workers = 4`, `export_view` has `workers` 4 and every other key it had before;
   - `supervise(q, 3, runner)` on an empty queue, with a runner that fails the test if called, leaves
     `q.workers == 3`;
   - with `export_dir` set to a folder that exists and one pending job, `supervise(q, 4, runner)`
     with a runner that reads `queue.json` while it runs sees `workers` 4 there.

## Do not
Change `main`, the default of `--workers`, or any other key of the export.

## Done when
Every check above passes in /work. Change only the listed paths. Then submit.
