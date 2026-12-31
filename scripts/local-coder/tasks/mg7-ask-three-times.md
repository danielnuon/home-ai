---
id: mg7-ask-three-times
kind: feature
risk: R2
priority: 7
steps: 35
minutes: 25
data_class: public
depends_on: [mg4-migration-run]
allowed_paths:
  - src/aiplatform/vault/migration_run.py
  - tests/aiplatform/test_mg7_ask_three_times.py
checks:
  - python -m pytest -q tests/aiplatform/test_mg7_ask_three_times.py tests/aiplatform/test_mg4a_desk_helpers.py tests/aiplatform/test_mg4_migration_run.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/migration_run.py tests/aiplatform/test_mg7_ask_three_times.py
  - ruff format --check src/aiplatform/vault/migration_run.py tests/aiplatform/test_mg7_ask_three_times.py
  - mypy --follow-imports=silent src/aiplatform/vault/migration_run.py
  - pydoclint src/aiplatform/vault/migration_run.py
---
# Migration: a busy tool server is not a stopped one

## Goal
In src/aiplatform/vault/migration_run.py, `tools_running` answers False at the first refused connection. A server whose waiting line is full can refuse one too. Ask again before believing it.

1. Move the present body of `tools_running` into a private function `_tools_answer(path: Path) -> bool` with a one-line docstring.
2. `tools_running` calls it up to three times, with `time.sleep(0.5)` between two calls. The first True is the answer; only three times False is False. A missing socket file is asked three times too.

Leave the docstring, signature and constants of `tools_running` alone: tests/aiplatform/test_pivot_contracts.py pins them. Import `time` as a module. Change no other function.

## Tests
Create tests/aiplatform/test_mg7_ask_three_times.py. Patch `migration_run._tools_answer` with a fake that returns the next value of a list, and `migration_run.time.sleep` with one that records its argument.
- False, False, False: the answer is False, after three calls and the sleeps `[0.5, 0.5]`.
- False, True: True after two calls. True: True after one call and no sleep.
- The path given reaches every call.

## Read only these
- `sed -n '/^def tools_running/,/^def run/p' src/aiplatform/vault/migration_run.py`
- `sed -n 15,35p src/aiplatform/vault/migration_run.py`

## Boundaries
Only the listed paths. Never edit a test_*contracts.py file. No network, no new packages, only made-up values. This guards a step that can't be undone easily: an independent reviewer reads every line.

## Done when
All checks pass.
