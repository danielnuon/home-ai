---
id: rw6d-window-closed
kind: feature
risk: R2
priority: 2
steps: 50
minutes: 40
data_class: public
depends_on: [rw6a-window-steps]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_rw6d_window_closed.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw6d_window_closed.py tests/aiplatform/test_lr6a_review_run.py tests/aiplatform/test_lr6_review_attempt.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6d_window_closed.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6d_window_closed.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: a review cut off by the Owner is not a failed review

## Goal
`review_attempt` in scripts/local-coder/task_queue.py: when `result["exit_status"]` is not "Submitted" or the verdict is "none", and `shim.window_open([name for name, _ in local_review.REVIEWERS])` is now False, raise `AttemptFailed("the review window closed", infra=True)`. The Owner took the model back; that is not the reviewer's failure and must not be stored as an unreadable verdict. A usable verdict from a submitted run counts even when the window has closed since. Change nothing else. This file is protected: an independent reviewer reads every line.

## Tests
Create tests/aiplatform/test_rw6d_window_closed.py. Set up as tests/aiplatform/test_lr6a_review_run.py does, and monkeypatch `task_queue.shim.window_open`.
- No usable verdict and the window closed: `infra` True. The window still open: `infra` False and feedback as before.
- `exit_status` "LimitsExceeded" and the window closed: `infra` True.
- A usable verdict from a submitted run and the window closed: the outcome is ok, and `window_open` need not be called.
- Through `q.finish`: with the window closed, the reviewed task gets no `local_review`.

## Read only these
- `sed -n '/^def review_attempt(/,/^def attempt(/p' scripts/local-coder/task_queue.py`
- `cat tests/aiplatform/test_lr6a_review_run.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
