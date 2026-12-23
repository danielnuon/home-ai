---
id: at3-queue-alerts
kind: feature
risk: R1
priority: 7
steps: 80
minutes: 50
data_class: public
allowed_paths:
  - src/control_center/backends/queue_alerts.py
  - tests/aiplatform/test_at3_queue_alerts.py
checks:
  - python -m pytest -q tests/aiplatform/test_at3_queue_alerts.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/control_center/backends/queue_alerts.py tests/aiplatform/test_at3_queue_alerts.py
  - ruff format --check src/control_center/backends/queue_alerts.py tests/aiplatform/test_at3_queue_alerts.py
  - mypy --follow-imports=silent src/control_center/backends/queue_alerts.py
  - pydoclint src/control_center/backends/queue_alerts.py
---
# Brain: alerts from the queue

## Goal
Write the bodies of `read_rows`, `QueueAlerts.alerts` and `QueueAlerts.act` in src/control_center/backends/queue_alerts.py, exactly as their docstrings say. Read the export with `control_center.backends.local_queue.read_export`. Read the store with `os.open(..., os.O_RDONLY | os.O_NOFOLLOW)` and accept only the documented shape. One `threading.Lock` in the object covers reading and writing in `act`. `NotFoundError` is in control_center.backends.errors. These are the only stubs: delete `_not_written` and the NoReturn import too.

## Tests
Create tests/aiplatform/test_at3_queue_alerts.py.
Use tmp_path, a clock the test moves and made-up rows.
- `read_rows`: a good row gives an open alert with the right `href` for both pages. Skipped: a missing key, an extra key, a number as title, an id with "/" or a capital or 81 characters, page "https://x.example", a title with a line break, a time without a zone. A repeated id counts once. 25 rows give 20, oldest first. None, a list and an export without `attention` give [].
- `alerts`: acknowledged ones are gone, also for a new object on the same store. A snoozed one is gone until exactly 4 hours later and then back. `reopen` brings one back.
- `act`: the returned alert has the new state, and `snoozed_until` only when snoozed. An id that isn't reported: NotFoundError, and no store is written. The store's mode is 600 and no temporary file is left.
- Ids that left the export leave the store at the next `act`.
- The store as broken JSON, a list, a folder or a symbolic link: the alerts are all shown. After `act` a link has been replaced and the file it named is unchanged.
- No export, a linked export and an export that isn't JSON: [].

## Read only these
- `sed -n '/^STORE/,$p' src/control_center/backends/queue_alerts.py`
- `sed -n '/^AlertState/,/^class TodayOverview/p' src/control_center/contract/today.py`
- `sed -n '/^def read_export/,/^def _text/p' src/control_center/backends/local_queue.py`
- `grep -n 'class NotFoundError' -A6 src/control_center/backends/errors.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values.

## Done when
All checks pass.
