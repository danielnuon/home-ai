---
id: wk2a-export-workers
kind: fix
risk: R1
priority: 5
steps: 45
minutes: 40
data_class: public
replaces: [wk2-workers-in-export]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wk2a_export_workers.py
checks:
  - python -m pytest -q tests/aiplatform/test_wk2a_export_workers.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_wk2a_export_workers.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_wk2a_export_workers.py
---
# Queue export: say how many jobs run at once

## Goal
Brain's Jobs page works out the time left from the number of workers. It reads `workers` at the top
level of the queue's export and assumes 2 when it is missing. The queue must report it.

## Read only these
- `grep -n "^class Queue:" -A20 scripts/local-coder/task_queue.py`
- `grep -n "^def export_view" -A24 scripts/local-coder/task_queue.py`
- `grep -n "^def supervise" -A12 scripts/local-coder/task_queue.py`

## Do
1. In `Queue.__init__`, right after `self.export_dir = export_dir`, add:
   ```python
   self.workers: int | None = None  # jobs at once; None until a supervisor starts
   ```
2. In `supervise`, right after the docstring and before `q.recover()`, add `q.workers = workers`.
3. In `export_view`, change `return {` to `view: dict[str, Any] = {`, keep every key as it is, and end
   the function with:
   ```python
   if q.workers is not None:
       view["workers"] = q.workers
   return view
   ```
4. Create the test file with exactly this, then run the checks:
   ```python
   """Tests that the queue's export says how many jobs run at once (wk2a)."""

   import sys
   from pathlib import Path
   from typing import Any

   import pytest

   sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
   import task_queue as tq


   def test_no_count_before_a_supervisor_starts(tmp_path: Path) -> None:
       """A queue nobody runs reports no worker count."""
       assert "workers" not in tq.export_view(tq.Queue(tmp_path), [], {}, {})


   def test_the_count_is_added_and_nothing_else_changes(tmp_path: Path) -> None:
       """With a count the export gains one key and keeps the others."""
       q = tq.Queue(tmp_path)
       before = set(tq.export_view(q, [], {}, {}))
       q.workers = 4
       view = tq.export_view(q, [], {}, {})
       assert view["workers"] == 4
       assert set(view) == before | {"workers"}


   def test_supervise_records_its_count(tmp_path: Path) -> None:
       """The supervisor sets the count it was started with."""

       def runner(*args: Any) -> Any:
           pytest.fail("an empty queue runs nothing")

       q = tq.Queue(tmp_path)
       tq.supervise(q, 3, runner)
       assert q.workers == 3
   ```

## Do not
Change `main`, the default of `--workers`, or any other key of the export. Add no other tests.

## Done when
Every check above passes in /work. Change only the listed paths. Then submit.
