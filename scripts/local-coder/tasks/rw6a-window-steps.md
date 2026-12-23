---
id: rw6a-window-steps
kind: feature
risk: R2
priority: 7
steps: 80
minutes: 60
data_class: public
depends_on: [rw5-window-requests]
gates: [done:lr7-plan-reviews, done:rw3-window-request, done:rw4-window-phases]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - config/factory/review_window.json
  - tests/aiplatform/test_rw6a_window_steps.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw6a_window_steps.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_scheduling.py tests/aiplatform/test_lr7_plan_reviews.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6a_window_steps.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6a_window_steps.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: the review window's steps

## Goal
In scripts/local-coder/task_queue.py, add a class that moves the queue through the phases of `scripts/local-coder/review_window.py`. Nothing uses it yet: rw6b connects it to `supervise`. This file is protected: an independent reviewer reads every line.

1. Create config/factory/review_window.json with `{"enabled": true, "start_hour": 1, "hours": 4}`.
2. Add `import review_window`.
3. `Window`, a small class before `supervise`: `__init__(self, q: Queue)` keeps the queue and sets `phase = "code"`. Its method `step(self, running: int, update: bool) -> str` returns the new phase:
   - Read the settings from `HERE.parent.parent / review_window.SETTINGS_FILE` with `parse_settings` (a missing or unreadable file counts as `""`).
   - Read the last night from `q.root / review_window.STATE_FILE` (missing or bad counts as `""`).
   - `window_open` is `shim.window_open([name for name, _ in local_review.REVIEWERS])`.
   - `waiting` is true when a task with `job` "review" is `pending`, or `local_review.candidates(...)` returns an id. Move the reading of the frontier file out of `plan_reviews` into a private helper and use it in both places.
   - `now` is `datetime.datetime.now()`, the Mac's local time without a zone (`# noqa: DTZ005`, the window is a wall-clock setting).
   - Call `next_phase`. On `opening`: write the state file with this night first, so a crash cannot try again all night; then `shim.set_window(review_window.ask_minutes(now, settings))`, read `window_open` again and call `next_phase` once more from `opening`.
   - In the phase `leaving` with nothing running and the window still open: `shim.set_window(0)`.
   - Log every change of phase with `q.log`, once.
   - An exception anywhere in a step is logged and leaves the phase as it is.

   Keep the clock and the settings each behind one small private method, so tests can replace them.

## Tests
Create tests/aiplatform/test_rw6a_window_steps.py. Import the module as tests/aiplatform/test_local_queue_scheduling.py does (its first 30 lines). Never run git, a model or the network: monkeypatch `task_queue.shim.window_open` and `task_queue.shim.set_window` with a fake worker that remembers whether it is open.
- Inside the window with a branch waiting: `code` to `closing` while one task runs; with none running, `set_window` gets the minutes `ask_minutes` gives and the phase is `review`; the state file holds this night.
- Nothing waiting any more: `leaving`, `set_window(0)` once, then `code`.
- The worker refuses to open: the phase is `code`, and a new `Window` on the same queue folder does not try again that night, but does the next night.
- The window closes by itself (the fake's flag drops) during `review`: `code`.
- A new `Window` while the worker's window is open: the first step gives `review`.
- `update` true during `review`: `leaving`, `set_window(0)`, `code`, `restart`.
- `set_window(0)` failing once: the phase stays `leaving`, and the next step asks again.
- Settings that are off, broken or missing: `set_window` is never called and the phase stays `code`.
- `window_open` raising: logged once per step, the phase is unchanged, nothing is raised.

## Read only these
- `cat scripts/local-coder/review_window.py`
- `sed -n '/^def plan_reviews(/,/^def id_list(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def candidates(/,/^def verdict_text(/p' scripts/local-coder/local_review.py`
- `sed -n '/^def window_open/,/^def free_port/p' scripts/local-coder/shim.py`
- `sed -n 1,30p tests/aiplatform/test_local_queue_scheduling.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
