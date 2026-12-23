---
id: rw6b-window-supervise
kind: feature
risk: R2
priority: 7
steps: 100
minutes: 60
data_class: public
depends_on: [rw6a-window-steps]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_rw6b_window_supervise.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw6b_window_supervise.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_scheduling.py tests/aiplatform/test_queue_sampling_clock.py tests/aiplatform/test_su1b_drain_restart.py tests/aiplatform/test_lr6_review_attempt.py tests/aiplatform/test_lr7_plan_reviews.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6b_window_supervise.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6b_window_supervise.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: one drain for code updates and the review window

## Goal
In scripts/local-coder/task_queue.py, replace the `draining` flag in `supervise` (added by su1b) with the phase from `Window` (added by rw6a), so that restarting on new code and opening the nightly review window are one mechanism. This file is protected: an independent reviewer reads every line.

1. `supervise`: a keyword-only argument `window: Window | None = None`. With one, call `window.step(len(running), <an update is waiting>)` each pass after `collect`, and claim only tasks for which `review_window.may_start(phase, task.get("job"))` is true. Filter before the slot rule (`choose`), so a review never takes a coder's slot. Without one, behave as phase `code` with no review tasks held back, so the older tests keep working.
   - `restart` with nothing running ends exactly as su1b's drain ends today: same log lines, same `control/supervisor.restart` file.
   - The supervisor returns when nothing is running, nothing may start and the phase is `code`. In any other phase it keeps polling.
   - `plan_reviews` runs only in the phase `review`, and at once when that phase begins.
   - Without `window`, su1b's own arguments and tests keep working.
2. `review_attempt` (from lr6): when the verdict is unusable or the run was not submitted, and `shim.window_open(...)` is now False, raise `AttemptFailed("the review window closed", infra=True)`. The Owner took the model back; that is not the reviewer's failure and must not be stored as an unreadable verdict.
3. `main` passes `window=Window(q)`.

Keep `supervise` flat: the linter refuses more nested blocks than it has today. The decisions are already in `Window`.

## Tests
Create tests/aiplatform/test_rw6b_window_supervise.py. Import the module as tests/aiplatform/test_local_queue_scheduling.py does (its first 30 lines). Use a scripted window: an object whose `step(running, update)` returns the next phase from a list and records its arguments. Fake the runner and the clock as test_su1b_drain_restart.py does.
- Phases `code`, `closing`, `review`, `leaving`, `code`: a code task and a review task are both ready. The code task starts only in `code`, the review only in `review`, nothing starts in the other two. Assert the order.
- `restart` with a task running: it is collected, then `control/supervisor.restart` exists and `supervise` returned.
- An update from `update_check` reaches `step` as `update=True` and stays true on later passes.
- Nothing is ready in `closing`, then `code`: `supervise` returns only in `code`.
- `plan_reviews` is called when `review` begins and not in `code`.
- Without `window`, a code task and a review task both run, as before.
- `review_attempt` with an unusable verdict: `infra` when `shim.window_open` is False, not `infra` when it is True.

## Read only these
- `sed -n '/^def next_phase/,$p' scripts/local-coder/review_window.py`
- `sed -n '/^class Window/,$p' scripts/local-coder/task_queue.py`
- `sed -n '/^def review_attempt(/,/^def attempt(/p' scripts/local-coder/task_queue.py`
- `sed -n 1,30p tests/aiplatform/test_local_queue_scheduling.py`
- `sed -n 1,70p tests/aiplatform/test_su1b_drain_restart.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
