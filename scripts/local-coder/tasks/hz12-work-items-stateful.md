---
id: hz12-work-items-stateful
kind: test
priority: 82
allowed_paths:
  - tests/aiplatform/test_hz_work_items_stateful.py
checks:
  - python -m pytest -q tests/aiplatform/test_hz_work_items_stateful.py
  - ruff check tests/aiplatform/test_hz_work_items_stateful.py
  - ruff format --check tests/aiplatform/test_hz_work_items_stateful.py
---
# Stateful test for the work-item rules

## Goal
A stateful property test for `WorkItems` in `src/aiplatform/development/work_items.py`: the no-code rule must hold under any sequence of commands. Tests go in a new file `tests/aiplatform/test_hz_work_items_stateful.py`. Phase 11 hardening (decision 235): these modules parse outside input or guard the pipeline's rules, and local-agent code has crashed on hostile input before.

## Read
`sed -n 1,105p src/aiplatform/development/work_items.py`, then the docstrings only (not bodies) of `create`, `get`, `gate_status`, `implementation_allowed`, `record_gate`, `advance`, `return_to`, `set_paused` and `cancel` (`grep -n "    def " src/aiplatform/development/work_items.py`, then `sed -n` each docstring). Copy the fixture from `sed -n 1,40p tests/aiplatform/test_development_rules.py`.

## Do
Write one `RuleBasedStateMachine` over one R1 item and one R0 item with rules record_gate (pass or fail, evidence `docs/work/<id>/x.md`), advance, return_to an earlier stage, pause/resume (catch `GateError` where documented). Invariants: `implementation_allowed` is never True unless the class's implementation gate is `passed` and the stage is at or past D4 and the item is active and not paused; the stage is always on the class's path; a stage is never left without its gate passed; after the third failure at one gate the item is blocked. Use `settings(max_examples=40, stateful_step_count=25, deadline=None)`. Add about 4 example tests.

## Rules
- Change only the one test file in `allowed_paths`. Never edit anything under `src/`.
- Property tests use Hypothesis (`from hypothesis import given, settings, strategies as st`); keep `@settings(max_examples=200, deadline=None)` or lower so the file runs in under 30 seconds.
- If a test shows that the code breaks its own docstring (a crash, a wrong answer), do not change the code and do not weaken the test: mark that test `@pytest.mark.xfail(strict=True, reason="BUG: <one line>")` and list each such bug in your final message. Claude reviews them.
- No tautological tests: every assertion must be able to fail on a plausible wrong implementation.
- Read only what "Read" lists, with `sed -n` line ranges; do not open whole files or other modules.
- Every test needs a one-line docstring. Write the file in two or three parts. Finish with `ruff format` and `ruff check --fix` on the test file.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
