---
id: hz02-frontmatter-problems-fuzz
kind: test
priority: 80
allowed_paths:
  - tests/aiplatform/test_hz_frontmatter_problems.py
checks:
  - python -m pytest -q tests/aiplatform/test_hz_frontmatter_problems.py
  - ruff check tests/aiplatform/test_hz_frontmatter_problems.py
  - ruff format --check tests/aiplatform/test_hz_frontmatter_problems.py
---
# Fuzz frontmatter problem reports

## Goal
Property and fuzz tests for `frontmatter_problems` in `src/aiplatform/development/docs_checks.py`. Tests go in a new file `tests/aiplatform/test_hz_frontmatter_problems.py`. Phase 11 hardening (decision 235): these modules parse outside input or guard the pipeline's rules, and local-agent code has crashed on hostile input before.

## Read
`sed -n 1,72p src/aiplatform/development/docs_checks.py` (constants), `sed -n 182,290p src/aiplatform/development/docs_checks.py` (`frontmatter_problems` and its checks), and `sed -n 1,30p tests/aiplatform/test_docs_frontmatter_problems.py` (a valid `GOOD` dict to copy).

## Do
About 10 tests: copy the `GOOD` dict; it gives `[]`; any dict of short text keys to text or list-of-text values never raises and returns a list of strings, each starting with `"<path>: "`; the result is the same when called twice; dropping each required key in turn gives at least one problem naming that key; an out-of-vocabulary `type` or `status` is reported; a bad date (`2026-13-40`, `26-1-1`) is reported; a list in a non-list key and a scalar in a list key are reported.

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
