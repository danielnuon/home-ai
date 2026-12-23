---
id: lt1-limit-policy
kind: feature
risk: R2
priority: 2
steps: 80
minutes: 45
data_class: public
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lt1_limit_policy.py
  - tests/aiplatform/test_local_queue_self_help.py
checks:
  - python -m pytest -q tests/aiplatform/test_lt1_limit_policy.py tests/aiplatform/test_local_queue_self_help.py tests/aiplatform/test_local_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lt1_limit_policy.py tests/aiplatform/test_local_queue_self_help.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lt1_limit_policy.py tests/aiplatform/test_local_queue_self_help.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: stop repeating a task that hit its time or step limit

## Goal
A task that ran out of time was retried unchanged: one task used three 48-minute attempts and failed the same way each time. Change `Queue.finish` in scripts/local-coder/task_queue.py so that a limit failure is retried at most once, and a time limit not at all. Then a person or the planner splits or rewrites the spec. This file is protected: an independent reviewer reads every line.

Add after the existing constants:

```python
SPLIT_NOTE = "needs a split or a rewrite: it hit its limit"
"""Prefix of the note on a task blocked by the limit rule; Brain and STATUS.md show it."""
```

Rules in `finish`, for a failed outcome (not ok, not infra):
1. `exit_status == "TimeExceeded"`: block at once, whatever attempts remain.
2. `exit_status == "LimitsExceeded"` when an earlier entry in `task["history"]` (before this outcome) also has `"LimitsExceeded"`: block at once. The bonus attempt is not given.
3. The first `LimitsExceeded`: unchanged. It is retried (with the bonus attempt when out of tries), and `attempt_limits` raises the limits as today.
4. When rule 1 or 2 blocks, set the note to `f"{SPLIT_NOTE} ({exit_status}); {original note}"` cut to 300 characters, and save the event as `"blocked"` with that note.
Everything else in `finish` stays as it is. Keep `finish` under the linter's complexity limits: put the new check in a small private helper `_limit_block(task, outcome) -> bool` and call it once.

In tests/aiplatform/test_local_queue_self_help.py, `test_step_limit_gets_one_bonus_attempt` expects a third attempt after two step-limit failures. Change only that test, so it expects: pending after the first step-limit failure, blocked after the second, with a note that starts with `tq.SPLIT_NOTE`. Rename it `test_second_step_limit_blocks`. Change nothing else in that file.

Create tests/aiplatform/test_lt1_limit_policy.py, using the same `_queue`, `_drop` and `_finish` helpers (copy them from test_local_queue_self_help.py with its imports). Tests:
- A TimeExceeded first attempt blocks with max_attempts 2, and the note starts with SPLIT_NOTE and contains "TimeExceeded".
- One LimitsExceeded leaves it pending; a later TimeExceeded blocks it.
- An ordinary failure, then a LimitsExceeded on the last attempt, still gets the bonus attempt (pending, max_attempts 3); a LimitsExceeded on that bonus attempt blocks it.
- Two ordinary failures block as before, and the note does not start with SPLIT_NOTE.
- An infra failure with exit_status TimeExceeded does not block (infra keeps its own rule).

## Read only these
- `sed -n '/    def finish(/,/    def write_status(/p' scripts/local-coder/task_queue.py`
- `sed -n 80,100p scripts/local-coder/task_queue.py`
- `sed -n 1,110p tests/aiplatform/test_local_queue_self_help.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
