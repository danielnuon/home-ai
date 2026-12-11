---
id: hz06-checklist-fuzz
kind: test
priority: 80
allowed_paths:
  - tests/aiplatform/test_hz_checklist.py
checks:
  - python -m pytest -q tests/aiplatform/test_hz_checklist.py
  - ruff check tests/aiplatform/test_hz_checklist.py
  - ruff format --check tests/aiplatform/test_hz_checklist.py
---
# Fuzz gate checklist checks

## Goal
Property and fuzz tests for `checklist_problems` in `src/aiplatform/development/conformance.py`. Tests go in a new file `tests/aiplatform/test_hz_checklist.py`. Phase 11 hardening (decision 235): these modules parse outside input or guard the pipeline's rules, and local-agent code has crashed on hostile input before.

## Read
`sed -n 1,37p src/aiplatform/development/conformance.py` and `sed -n 155,256p src/aiplatform/development/conformance.py`.

## Do
About 10 tests: any markdown with any gate in `G1..G8` and class `R0`/`R1` never raises and returns strings; a checklist with every box checked gives `[]`; unchecking one box reports it; `[x]` and `[X]` both count as checked if the docstring says so; boxes outside the gate's section do not count; a missing section is reported; unknown gate or class behave as the docstring says.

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
