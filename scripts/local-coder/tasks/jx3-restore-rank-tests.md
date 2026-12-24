---
id: jx3-restore-rank-tests
kind: tests
risk: R1
priority: 5
steps: 30
minutes: 30
data_class: public
depends_on: [jx2-export-window-tests]
allowed_paths:
  - tests/aiplatform/test_jx1_export_window.py
checks:
  - python -m pytest -q tests/aiplatform/test_jx1_export_window.py
  - ruff check tests/aiplatform/test_jx1_export_window.py
  - ruff format --check tests/aiplatform/test_jx1_export_window.py
  - python -c "import pathlib; s = pathlib.Path('tests/aiplatform/test_jx1_export_window.py').read_text(); f = lambda n, *w: all(x in s.split('def ' + n + '(')[1].split('def test_')[0] for x in w); assert f('test_limit_1_running_wins', 'pending', 'review', 'blocked', 'running'); assert f('test_limit_1_blocked_wins_without_running', 'pending', 'review', 'blocked')"
---
# Restore two ranking tests

## Goal
The last change cut two tests down to a closed task against one open task. They must again rank
every open state against each other.

## Read only these
- `grep -n "def test_limit_1_running_wins" -A34 tests/aiplatform/test_jx1_export_window.py`

## Do
Replace the whole of `test_limit_1_running_wins` and `test_limit_1_blocked_wins_without_running`
with exactly this:
   ```python
   def test_limit_1_running_wins() -> None:
       """Limit 1 with a pending, a review, a blocked and a running task: the running one."""
       tasks = [
           _task("a", "pending", "2025-01-01"),
           _task("b", "review", "2025-01-02"),
           _task("c", "blocked", "2025-01-03"),
           _task("d", "running", "2025-01-04"),
       ]
       result = tq.export_window(tasks, limit=1)
       assert len(result) == 1
       assert result[0]["id"] == "d"


   def test_limit_1_blocked_wins_without_running() -> None:
       """Without running, the blocked one."""
       tasks = [
           _task("a", "pending", "2025-01-01"),
           _task("b", "review", "2025-01-02"),
           _task("c", "blocked", "2025-01-03"),
       ]
       result = tq.export_window(tasks, limit=1)
       assert len(result) == 1
       assert result[0]["id"] == "c"
   ```

## Do not
Change, add or remove any other test, or any other file.

## Done when
Every check above passes in /work. Change only the listed path. Then submit.
