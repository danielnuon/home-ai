---
id: rfm7-night-scan-hook
kind: feature
risk: R2
priority: 65
steps: 90
minutes: 60
data_class: public
gates: [done:rfm6-night-scan, done:rw6b-window-supervise, done:lr7-plan-reviews]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_rfm7_night_scan_hook.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm7_night_scan_hook.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_rfm7_night_scan_hook.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_rfm7_night_scan_hook.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
  - pydoclint scripts/local-coder/task_queue.py
---
# Queue: start the scan once a night

## Goal
Wire scripts/local-coder/night_scan.py into `supervise` in scripts/local-coder/task_queue.py. The scan takes one worker slot and never delays or stops a task.
- `STATE = "night-scan.json"` in the queue folder holds `{"night": "<date>"}`. Read it tolerantly (missing or broken means ""), and write it with the module's existing atomic JSON helper before the scan starts, so a crash means one missed night and never a loop.
- In the loop, after ready tasks were started: when no scan is running, a slot is free, the queue is not draining or in a review window, and `night_scan.due(...)`, submit `_night_scan(q)` to the pool. A running scan counts as one used slot. It is not a task: it never enters `running`, `collect` or `queue.json`.
- `run_contained` stops at 900 seconds, but the four checks may take 2,400 together. Give it a last keyword argument `timeout: int = 900`, passed to `sh`; every present call keeps 900. The scan passes `SCAN_TIMEOUT_S = 2_700`.
- `_night_scan(q)` resolves the commit of `origin/main` in REPO, calls `night_scan.scan` with `run_contained` (class "build", its own log `runs/night-scan.log`) and `night_scan.publish(..., EXPORT_DIR)`. Every exception is caught and becomes one `q.log` line.
- `supervise` returns only when no task and no scan is running.
Read `supervise` as it is now: earlier tasks added window and drain phases. Fit into them and change none of their rules.

## Tests
Create tests/aiplatform/test_rfm7_night_scan_hook.py:
Import the queue as tests/aiplatform/test_local_queue.py does (its first 40 lines). Monkeypatch `night_scan.scan`, `night_scan.publish` and `night_scan.due`; no Docker and no git.
- Due: one scan runs, the state file has the date, and the export was published. A second `supervise` the same night runs none.
- With one worker and one ready task the task runs first, and at no time do more than one of the two run.
- A scan that raises gives one log line; the tasks still finish and `supervise` returns.
- Not due, draining, or in a review window: no scan. A broken state file does not raise.
- The scan's container call gets 2,700 seconds and a task's check still gets 900 (patch `sh`).
- queue.json never lists the scan.

## Read only these
- `sed -n '/^def supervise(/,/^def main(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def run_contained(/,/^def publish(/p' scripts/local-coder/task_queue.py`
- `grep -n '^def \|^[A-Z_]* =' scripts/local-coder/night_scan.py scripts/local-coder/task_queue.py`
- `sed -n 1,40p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
