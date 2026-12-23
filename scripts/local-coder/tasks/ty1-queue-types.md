---
id: ty1-queue-types
kind: fix
risk: R2
priority: 0
steps: 20
minutes: 20
data_class: public
allowed_paths:
  - scripts/local-coder/task_queue.py
checks:
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
  - ruff check scripts/local-coder/task_queue.py
  - ruff format --check scripts/local-coder/task_queue.py
  - python -m pytest -q tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_split.py tests/aiplatform/test_local_queue_metrics.py
---
# Queue: make task_queue.py pass its type check

## Goal
`mypy --follow-imports=silent scripts/local-coder/task_queue.py` reports six old errors on main, so every task with that check fails. Make exactly these three edits in scripts/local-coder/task_queue.py. They change types only, never behaviour.

1. In `Queue.supersede`, change the line `        if why:` to `        if old is None or why:`.
2. In `hourly_activity`, replace the line that starts `    buckets = {h:` with:
```python
    buckets: dict[datetime.datetime, dict[str, Any]] = {
        h: {"hour": h.isoformat(), "started": 0, "finished": 0, "failed": 0} for h in hours
    }
```
3. In `review_lists`, change `    out = []` to `    out: list[dict[str, str]] = []`.

No new tests: the type check is the test. Change nothing else, and add no `type: ignore`.

## Read only these
- `grep -n 'if why:\|buckets = {h\|    out = \[\]' scripts/local-coder/task_queue.py`

## Boundaries
Only the listed path. Never edit tests/aiplatform/test_factory_contracts.py. No network, no new packages.

## Done when
All checks pass.
