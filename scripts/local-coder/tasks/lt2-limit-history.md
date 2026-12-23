---
id: lt2-limit-history
kind: fix
risk: R2
priority: 3
steps: 50
minutes: 35
data_class: public
depends_on: [lt1f-limit-before-bonus]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lt1_limit_policy.py
checks:
  - python -m pytest -q tests/aiplatform/test_lt1_limit_policy.py tests/aiplatform/test_local_queue_self_help.py tests/aiplatform/test_local_queue.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lt1_limit_policy.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lt1_limit_policy.py
---
# Limit rule: judge only the current spec's attempts

## Finding from review
Dropping a rewritten spec under the same id keeps the task's old history (`new_task` copies it) and sets
`attempts` to 0. `_limit_block` looks at the whole history, so a `LimitsExceeded` from before the rewrite
blocks the new spec after its first one. The same happens after a `retry` control.

This file is protected: an independent reviewer reads every line.

## Read only these
- `sed -n '/    def _limit_block(/,/    def write_status(/p' scripts/local-coder/task_queue.py`
- `sed -n 1,50p tests/aiplatform/test_lt1_limit_policy.py`

## Do
Change only the `LimitsExceeded` part of `_limit_block`. Look only at this spec's earlier attempts: take
the history before this outcome, leave out entries with `infra` true, and keep the last `attempts - 1` of
them (none when `attempts` is 1 or less). `task["attempts"]` counts the current attempt and starts at 0
for a new spec or a `retry`. Say this in the docstring. Do not change `finish`.

## New tests in test_lt1_limit_policy.py
- `LimitsExceeded` once, then the same id dropped again through `_drop`, then `LimitsExceeded` once: the
  task is pending, not blocked. One more `LimitsExceeded` blocks it. The first half must fail before your
  change.
- The same with a `retry` control in place of the second drop: write `control/<id>.retry` and call
  `q.apply_controls()`. (`retry` acts only on some states, so block the task first with a second
  `LimitsExceeded`.)
- `LimitsExceeded`, then an infra failure, then `LimitsExceeded`: blocked.

## Boundaries
No other function changes. Made-up values only.

## Done when
Every check above passes in /work. Then submit.
