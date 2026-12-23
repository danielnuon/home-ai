---
id: wn3-write-week
kind: feature
risk: R2
priority: 9
steps: 70
minutes: 45
data_class: public
depends_on: [wn2-numbers]
allowed_paths:
  - scripts/local-coder/weekly_numbers.py
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wn3_write_week.py
checks:
  - python -m pytest -q tests/aiplatform/test_wn3_write_week.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/weekly_numbers.py scripts/local-coder/task_queue.py tests/aiplatform/test_wn3_write_week.py
  - ruff format --check scripts/local-coder/weekly_numbers.py scripts/local-coder/task_queue.py tests/aiplatform/test_wn3_write_week.py
  - mypy --follow-imports=silent scripts/local-coder/weekly_numbers.py scripts/local-coder/task_queue.py
  - pydoclint scripts/local-coder/weekly_numbers.py scripts/local-coder/task_queue.py
---
# Weekly numbers: once a week from the queue

## Goal
1. Write the body of `write` in scripts/local-coder/weekly_numbers.py, exactly as its docstring says. The files are `metrics.jsonl`, `occupancy.jsonl` and `main_heal.CLOSED` in the queue folder. Delete its `_ = ...` and `_not_written(...)` lines, then `_not_written` and the NoReturn import: it is the last stub.
2. In `_finish` of scripts/local-coder/task_queue.py, before `q.write_status()`, call `weekly_numbers.write(q.root, datetime.datetime.now(datetime.UTC))` inside `try`; on `Exception` as err call `q.log(f"weekly numbers failed: {type(err).__name__}")`. The queue starts and stops many times a day, so once a week it writes. Add `import weekly_numbers` beside the other sibling imports. Nothing else changes.

## Tests
Create tests/aiplatform/test_wn3_write_week.py.
Import the queue as tests/aiplatform/test_local_queue.py does (its first 40 lines). Use tmp_path.
- `write` on Wednesday 2026-12-23 12:00 UTC writes `weekly/2026-W51.json` and the page, and returns True; the figures' `end` is 2026-12-21T00:00:00+00:00. A second call the same week returns False and leaves both files' times alone. On Monday 2026-12-28 00:00 it writes `2026-W52.json`.
- 2027-01-05 gives `2026-W53.json`.
- The JSON write patched to fail once: the page may be there, the JSON is not, no temporary file is left, and the next call writes both.
- `weekly` as a symbolic link: OSError, nothing behind it.
- `_finish(q, None)` writes the page and `queue.json` lists it under `reviews`. With `weekly_numbers.write` patched to raise RuntimeError("marker"): the status is still written, the log has "RuntimeError" and not "marker".

## Read only these
- `sed -n '/^def write(/,$p' scripts/local-coder/weekly_numbers.py`
- `sed -n '/^def _finish(/,/^def main(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^import /p;/^from /p' scripts/local-coder/task_queue.py`
- `sed -n '/^def review_lists(/,/^def export_view(/p' scripts/local-coder/task_queue.py`
- `sed -n 1,40p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
