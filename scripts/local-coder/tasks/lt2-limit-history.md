---
id: lt2-limit-history
kind: fix
risk: R2
priority: 30
steps: 60
minutes: 40
data_class: public
depends_on: []
gates: [done:lt1-limit-policy]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lt1_limit_policy.py
checks:
  - python -m pytest -q tests/aiplatform/test_lt1_limit_policy.py tests/aiplatform/test_local_queue_self_help.py tests/aiplatform/test_local_queue.py
  - mypy scripts/local-coder/task_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lt1_limit_policy.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lt1_limit_policy.py
---
# Limit rule: judge only the current spec's attempts, and don't announce a retry it won't give

## Findings from review
1. Dropping a rewritten spec under the same id keeps the task's old history (`new_task` copies it) and
   sets `attempts` to 0. `_limit_block` looks at the whole history, so a `LimitsExceeded` from before
   the rewrite blocks the new spec after its first one. The same happens after a `retry` control.
2. When the second `LimitsExceeded` uses the last try, `finish` first gives the bonus attempt
   (`max_attempts` goes up by one, an `auto_retry` event says "one more attempt") and only then blocks.
   Brain shows a retry that never happens.

This file is protected: an independent reviewer reads every line.

## Read only these
- `grep -n "def _limit_block" scripts/local-coder/task_queue.py`, then from that line to `def write_status`
- `sed -n 1,50p tests/aiplatform/test_lt1_limit_policy.py`

## Do
1. `_limit_block`: for `LimitsExceeded`, look only at this spec's earlier attempts. Take the history
   before this outcome, leave out entries with `infra` true, and keep the last `attempts - 1` of them
   (none when `attempts` is 1 or less). `task["attempts"]` counts the current attempt and starts at 0
   for a new spec or a `retry`.
2. `finish`: call `_limit_block` once, right after the branch that returns for an ok outcome, and keep
   the answer in a local variable. `attempts` must still hold its original value there, because later
   lines change it. When it is true, set the state and note as now, save the `blocked` event and return.
   The infra, `final`, bonus and feedback code then never runs for a blocked task. Remove the old call.
3. Everything else in `finish` stays the same.

## New tests in test_lt1_limit_policy.py
- `LimitsExceeded` once, then the same id dropped again through `_drop`, then `LimitsExceeded` once:
  the task is pending, not blocked. One more `LimitsExceeded` blocks it.
- With `max_attempts` 2, two `LimitsExceeded` in a row: blocked, `max_attempts` still 2,
  `bonus_attempt` not set, and `events.jsonl` in the queue folder has no `auto_retry` event for it.
- `LimitsExceeded`, then an infra failure, then `LimitsExceeded`: blocked.

## Boundaries
No other function changes. Made-up values only.

## Done when
Every check above passes in /work. Then submit.
