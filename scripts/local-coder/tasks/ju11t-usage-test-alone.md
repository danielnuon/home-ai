---
id: ju11t-usage-test-alone
kind: tests
risk: R0
priority: 8
steps: 25
minutes: 20
data_class: public
allowed_paths:
  - tests/aiplatform/test_queue_usage_handoff.py
checks:
  - python -m pytest -q tests/aiplatform/test_queue_usage_handoff.py
  - ruff check tests/aiplatform/test_queue_usage_handoff.py
  - ruff format --check tests/aiplatform/test_queue_usage_handoff.py
---
# Make the token usage test pass when it runs alone

## Goal
tests/aiplatform/test_queue_usage_handoff.py passes in the full suite but fails on its own with
`assert 'infra' == 'failed'`. `execute` now calls `preflight` first, and `preflight` imports `run`,
which needs a package the test environment lacks. In the full suite another test has already put a
stand-in `run` in place. Any task that names this file in its checks would fail for no reason.

## Read only these
- `sed -n 1,65p tests/aiplatform/test_queue_usage_handoff.py`
- `grep -n -A3 "^def preflight" scripts/local-coder/task_queue.py`

## Do
1. In the `with (...)` block, also patch `preflight` on `tq` with a function that takes any
   arguments and returns `(True, "")`.
2. Keep every assertion as it is.

## Do not
Change task_queue.py, skip the test, or weaken an assertion.

## Done when
The file passes when it is the only one run.
