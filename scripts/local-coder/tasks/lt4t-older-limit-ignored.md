---
id: lt4t-older-limit-ignored
kind: test
risk: R2
priority: 40
steps: 30
minutes: 20
data_class: public
gates: [done:lt3-current-spec-limits]
allowed_paths:
  - tests/aiplatform/test_lt1_limit_policy.py
checks:
  - python -m pytest -q tests/aiplatform/test_lt1_limit_policy.py
  - ruff check tests/aiplatform/test_lt1_limit_policy.py
  - ruff format --check tests/aiplatform/test_lt1_limit_policy.py
---
# Test: a step limit before the rewrite stays out of the count on the second attempt

`Queue._limit_block` looks at the last `attempts - 1` earlier entries. No test fails when it looks at one
entry too many. Add one test at the end of the file. Send one short command per reply.

## Read only this
- `sed -n '/^def test_rewritten_spec_starts_a_new_count/,/^def test_infra/p' tests/aiplatform/test_lt1_limit_policy.py`

## The test: `test_older_limit_is_ignored_on_the_second_attempt`
Build `text` as in the test you just read. Then:
1. `_drop`, one `LimitsExceeded` attempt.
2. `_drop` the same id with `"Smaller.\n"` added.
3. One attempt with `exit_status="Submitted", note="check failed"`: the state is `pending`.
4. One `LimitsExceeded` attempt: the state is `pending`, because the only step limit of this spec is the
   current one.

Change nothing else. Submit when every check above passes in /work.
