---
id: ob5-queue-collects
kind: feature
risk: R2
priority: 5
steps: 70
minutes: 45
data_class: public
depends_on: [ob2-collect]
gates: [done:su1b-drain-restart]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - scripts/local-coder/com.aiplatform.local-queue.plist
  - tests/aiplatform/test_ob5_queue_collects.py
checks:
  - python -m pytest -q tests/aiplatform/test_ob5_queue_collects.py tests/aiplatform/test_local_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_ob5_queue_collects.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_ob5_queue_collects.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
  - pydoclint scripts/local-coder/task_queue.py
---
# Queue: collect Brain's decisions on every pass

## Goal
Nothing calls `outbox.collect` yet, so a confirmed idea would never reach the queue.
1. In scripts/local-coder/task_queue.py import `outbox` beside the other sibling modules. Add `OUTBOX_DIR = Path(os.environ.get("AIPLATFORM_OUTBOX", outbox.OUTBOX))` next to `EXPORT_DIR`.
2. Add a private function `_collect_decisions(q: Queue) -> None` that calls `outbox.collect(OUTBOX_DIR, q.root / "work")` and passes each returned line to `q.log`. An `OSError` or `ValueError` is logged as `outbox: failed` with no other text, and the supervisor goes on.
3. In `supervise`, call it just before `q.ingest()`.
4. In scripts/local-coder/com.aiplatform.local-queue.plist add `<string>/var/aiplatform/requests</string>` to `WatchPaths`, so a confirmation wakes an idle queue. Change nothing else in it.

## Tests
Create tests/aiplatform/test_ob5_queue_collects.py. Import the queue as tests/aiplatform/test_local_queue.py does; monkeypatch `OUTBOX_DIR` to tmp_path.
- With one request waiting, `supervise` with no tasks creates work/<item>/request.md, logs the line and returns.
- `outbox.collect` raising OSError is logged without its text, and a ready task still runs.
- The call comes before ingest (record the order with monkeypatched functions).
- The plist parses with plistlib and WatchPaths ends with /var/aiplatform/requests.

## Read only these
- `grep -n '^import\|^from\|^EXPORT_DIR' scripts/local-coder/task_queue.py`
- `sed -n '/^def supervise/,/^def main/p' scripts/local-coder/task_queue.py`
- `cat scripts/local-coder/com.aiplatform.local-queue.plist`
- `sed -n 1,40p tests/aiplatform/test_local_queue.py`
- `grep -n -B12 'supervise(' tests/aiplatform/test_queue_sampling_clock.py | head -60`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
