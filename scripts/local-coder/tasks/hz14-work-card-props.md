---
id: hz14-work-card-props
kind: test
priority: 80
allowed_paths:
  - tests/control_center/test_hz_work_card.py
checks:
  - python -m pytest -q tests/control_center/test_hz_work_card.py
  - ruff check tests/control_center/test_hz_work_card.py
  - ruff format --check tests/control_center/test_hz_work_card.py
---
# Property tests for Work cards

## Goal
Property tests for `stage_rail` and `to_work_item` in `src/control_center/backends/engine/work_items.py`. Tests go in a new file `tests/control_center/test_hz_work_card.py`. Phase 11 hardening (decision 235): these modules parse outside input or guard the pipeline's rules, and local-agent code has crashed on hostile input before.

## Read
`sed -n 1,125p src/control_center/backends/engine/work_items.py` and the `summary` helper in `sed -n 1,25p tests/control_center/test_engine_work_items_card.py`.

## Do
About 10 tests over generated summaries (class R0/R1, state, stage on the class's path or None, paused, progress `n/m` with 0<=n<=m): `stage_rail` has one entry per stage of the path, at most one `current`, and done stages come before it; `progress` is in [0, 1]; status comes from `STATE_STATUS` except paused active; `waiting_on_owner` is True exactly for active items at D0; `now` is empty exactly when stage is None; the result always validates as `WorkItem`.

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
