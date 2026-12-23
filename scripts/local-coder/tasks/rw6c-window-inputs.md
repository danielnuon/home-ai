---
id: rw6c-window-inputs
kind: feature
risk: R2
priority: 2
steps: 70
minutes: 50
data_class: public
depends_on: [rw5-window-requests]
gates: [done:lr7-plan-reviews, done:rw3-window-request, done:rw4-window-phases]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - config/factory/review_window.json
  - tests/aiplatform/test_rw6c_window_inputs.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw6c_window_inputs.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_lr7_plan_reviews.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6c_window_inputs.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6c_window_inputs.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: what the review window looks at

## Goal
In scripts/local-coder/task_queue.py, add the small reading parts of a class that will move the queue through the phases of `scripts/local-coder/review_window.py`. Nothing uses it yet. This file is protected: an independent reviewer reads every line.

1. Create config/factory/review_window.json with `{"enabled": true, "start_hour": 1, "hours": 4}`.
2. Add `import review_window`.
3. Move the reading and parsing of the frontier file out of `plan_reviews` into a function `_frontier(q: Queue) -> dict[str, dict[str, Any]]`, and use it there. A missing file counts as empty.
4. `Window`, a small class before `supervise`: `__init__(self, q: Queue)` keeps the queue and sets `phase = "code"`. Four private methods:
   - `_now()`: `datetime.datetime.now()`, the Mac's local time without a zone (`# noqa: DTZ005`, the window is a wall-clock setting).
   - `_settings()`: `review_window.parse_settings` of `HERE.parent.parent / review_window.SETTINGS_FILE`; a missing or unreadable file counts as `""`.
   - `_last_night()`: the text of `q.root / review_window.STATE_FILE`, stripped; missing or unreadable counts as `""`.
   - `_waiting()`: true when a task with `job` "review" is `pending`, or `local_review.candidates(q.tasks(), _frontier(q))` returns an id.

## Tests
Create tests/aiplatform/test_rw6c_window_inputs.py. Import the module as tests/aiplatform/test_local_queue_scheduling.py does (its first 30 lines).
- The config file in the repo parses to `enabled` True, `start_hour` 1 and `hours` 4 (`Window(q)._settings()`).
- With `task_queue.HERE` pointing into `tmp_path`: a missing, a broken and a binary settings file each give `review_window.Settings()`.
- `_last_night`: missing file, a folder of that name, bytes that are not UTF-8: "". A date with a line break after it: the date.
- `_waiting`: False for an empty queue; True for a pending review task; False for a running one alone; True for a code task that `candidates` returns.
- `plan_reviews` still reads the frontier file: the tests of lr7 cover it.

## Read only these
- `sed -n '/^SETTINGS_FILE/,/^def _not/p;/^class Settings/,/^def night/p' scripts/local-coder/review_window.py`
- `sed -n '/^def plan_reviews(/,/^def /p' scripts/local-coder/task_queue.py`
- `sed -n '/^def candidates(/,/^    """$/p' scripts/local-coder/local_review.py`
- `sed -n 1,30p tests/aiplatform/test_local_queue_scheduling.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
