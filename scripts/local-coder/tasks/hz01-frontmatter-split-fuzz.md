---
id: hz01-frontmatter-split-fuzz
kind: test
priority: 80
allowed_paths:
  - tests/aiplatform/test_hz_frontmatter_split.py
checks:
  - python -m pytest -q tests/aiplatform/test_hz_frontmatter_split.py
  - ruff check tests/aiplatform/test_hz_frontmatter_split.py
  - ruff format --check tests/aiplatform/test_hz_frontmatter_split.py
---
# Fuzz the frontmatter splitter

## Goal
Property and fuzz tests for `split_frontmatter` in `src/aiplatform/development/docs_checks.py`. Tests go in a new file `tests/aiplatform/test_hz_frontmatter_split.py`. Phase 11 hardening (decision 235): these modules parse outside input or guard the pipeline's rules, and local-agent code has crashed on hostile input before.

## Read
`sed -n 1,180p src/aiplatform/development/docs_checks.py` (constants and `split_frontmatter` with its helpers).

## Do
About 10 tests: any `st.text()` gives None or a `(dict, str)` and never raises; text not starting with the opening `---` line gives None; a document built from generated simple keys (`[a-z_]{1,12}`) and plain values (letters and digits) round-trips every key and value; a `[a, b]` value becomes a list of stripped items and `[]` an empty list; quoted scalars lose their quotes; a duplicate key gives what the docstring says; CRLF line endings behave as the docstring says; a value like `__import__('os').system('x')` stays a plain string; a missing closing `---` gives None.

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
