---
id: hz05-conformance-rows-fuzz
kind: test
priority: 80
allowed_paths:
  - tests/aiplatform/test_hz_conformance_rows.py
checks:
  - python -m pytest -q tests/aiplatform/test_hz_conformance_rows.py
  - ruff check tests/aiplatform/test_hz_conformance_rows.py
  - ruff format --check tests/aiplatform/test_hz_conformance_rows.py
---
# Fuzz the conformance table parser

## Goal
Property and fuzz tests for `parse_rows` and `conformance_problems` in `src/aiplatform/development/conformance.py`. Tests go in a new file `tests/aiplatform/test_hz_conformance_rows.py`. Phase 11 hardening (decision 235): these modules parse outside input or guard the pipeline's rules, and local-agent code has crashed on hostile input before.

## Read
`sed -n 1,155p src/aiplatform/development/conformance.py`.

## Do
About 10 tests: any markdown text gives a list of `Row` from `parse_rows` without raising; a generated well-formed table round-trips every cell; rows outside the table, separator rows and the header are not returned; pipes inside cells and ragged rows behave as the docstring says; `conformance_problems` on any list of parsed rows never raises and is deterministic; a fully compliant row gives no problem and each single bad field gives one.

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
