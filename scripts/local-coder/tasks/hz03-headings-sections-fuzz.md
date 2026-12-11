---
id: hz03-headings-sections-fuzz
kind: test
priority: 80
allowed_paths:
  - tests/aiplatform/test_hz_headings.py
checks:
  - python -m pytest -q tests/aiplatform/test_hz_headings.py
  - ruff check tests/aiplatform/test_hz_headings.py
  - ruff format --check tests/aiplatform/test_hz_headings.py
---
# Fuzz heading and template-section checks

## Goal
Property and fuzz tests for `headings` and `missing_sections` in `src/aiplatform/development/docs_checks.py`. Tests go in a new file `tests/aiplatform/test_hz_headings.py`. Phase 11 hardening (decision 235): these modules parse outside input or guard the pipeline's rules, and local-agent code has crashed on hostile input before.

## Read
`grep -n "^def " src/aiplatform/development/docs_checks.py`, then `sed -n` the ranges of `headings` and `missing_sections` (docstring and body) and the `TEMPLATE_SECTIONS` constant.

## Do
About 10 tests: any text gives a list of strings from `headings` without raising; `## X` lines inside fenced code blocks are not headings; level-1 and level-3 headings are not returned; generated heading lists round-trip through a body built from them; `missing_sections` on a body holding every section of each template gives `[]`; removing one section reports exactly that one; unknown template names behave as the docstring says.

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
