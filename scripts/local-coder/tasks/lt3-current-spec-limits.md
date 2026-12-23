---
id: lt3-current-spec-limits
kind: fix
risk: R2
priority: 3
steps: 40
minutes: 30
data_class: public
depends_on: [lt1f-limit-before-bonus]
replaces: [lt2-limit-history]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_lt1_limit_policy.py
checks:
  - python -m pytest -q tests/aiplatform/test_lt1_limit_policy.py tests/aiplatform/test_local_queue_self_help.py tests/aiplatform/test_local_queue.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_lt1_limit_policy.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_lt1_limit_policy.py
---
# Count step limits from the current spec only

A rewritten spec keeps the task's old history, so an old `LimitsExceeded` blocks the new spec after its
first one. Fix one block of code and add two tests. Send one short command per reply.

## Read only this
- `sed -n '/    def _limit_block(/,/    def finish(/p' scripts/local-coder/task_queue.py`
- `sed -n 25,50p tests/aiplatform/test_lt1_limit_policy.py`

## Step 1: the code
In `_limit_block`, under `if exit_status == "LimitsExceeded":`, replace the `history` line and the `for`
loop with three statements:
1. `earlier`: the entries of `task.get("history", [])[:-1]` whose `infra` is not true.
2. `recent`: the last `task["attempts"] - 1` entries of `earlier`, or an empty list when
   `task["attempts"]` is 1 or less.
3. return whether any entry of `recent` has `exit_status` equal to `"LimitsExceeded"`.

Add one comment: `attempts` restarts at 0 for a new spec or a retry, so older entries don't count.

## Step 2: two tests at the end of the test file
Build the text as `GOOD.format(id="r").replace("id: r", "id: r\nsteps: 100\nminutes: 40")`. End every
attempt with `_finish(q, "r", exit_status="LimitsExceeded", note="limit")`.
- `test_rewritten_spec_starts_a_new_count`: `_drop`, one limit, `_drop` the same id again with
  `"Smaller.\n"` added to the text, one limit: the state is `pending`. One more limit: `blocked`.
- `test_infra_failure_between_limits_still_blocks`: `_drop`, one limit, then
  `_finish(q, "r", infra=True, note="worker down")`, then one limit: `blocked`.

Change nothing else. Submit when every check above passes in /work.
