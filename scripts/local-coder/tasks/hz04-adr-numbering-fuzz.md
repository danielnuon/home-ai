---
id: hz04-adr-numbering-fuzz
kind: test
priority: 80
allowed_paths:
  - tests/aiplatform/test_hz_adr_numbering.py
checks:
  - python -m pytest -q tests/aiplatform/test_hz_adr_numbering.py
  - ruff check tests/aiplatform/test_hz_adr_numbering.py
  - ruff format --check tests/aiplatform/test_hz_adr_numbering.py
---
# Fuzz ADR numbering checks

## Goal
Property and fuzz tests for `adr_numbering_problems` in `src/aiplatform/development/docs_checks.py`. Tests go in a new file `tests/aiplatform/test_hz_adr_numbering.py`. Phase 11 hardening (decision 235): these modules parse outside input or guard the pipeline's rules, and local-agent code has crashed on hostile input before.

## Read
`grep -n "^def \|^ADR_ID" src/aiplatform/development/docs_checks.py`, then `sed -n` the range of `adr_numbering_problems` and the `ADR_ID` constant.

## Do
About 8 tests: any list of text ids never raises and returns strings; a gap-free sequence `ADR-1..ADR-n` gives `[]`; a duplicate, a gap and a malformed id are each reported; order of input does not change whether a problem is reported; the result is deterministic.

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
