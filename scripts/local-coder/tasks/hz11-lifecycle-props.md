---
id: hz11-lifecycle-props
kind: test
priority: 80
allowed_paths:
  - tests/aiplatform/test_hz_lifecycle.py
checks:
  - python -m pytest -q tests/aiplatform/test_hz_lifecycle.py
  - ruff check tests/aiplatform/test_hz_lifecycle.py
  - ruff format --check tests/aiplatform/test_hz_lifecycle.py
---
# Property tests for the stage lifecycle

## Goal
Property tests for `src/aiplatform/development/lifecycle.py`. Tests go in a new file `tests/aiplatform/test_hz_lifecycle.py`. Phase 11 hardening (decision 235): these modules parse outside input or guard the pipeline's rules, and local-agent code has crashed on hostile input before.

## Read
`sed -n 1,135p src/aiplatform/development/lifecycle.py`.

## Do
About 10 tests: for every accepted class, `path` starts at D0 and walking `next_stage` from None visits exactly `path` then None; R3 and unknown classes raise `RiskClassError`; every gate in `GATE_AFTER` closes a stage on some path; `implementation_gate` is G1 for R0 and G4 otherwise; `may_raise` never allows going down and is consistent with the order R0<R1<R2<R3; `STAGE_LEAD` names a lead for every stage; `WIP_STAGES` are on every R1 path.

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
