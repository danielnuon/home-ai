---
id: hz07-review-match-props
kind: test
priority: 80
allowed_paths:
  - tests/aiplatform/test_hz_review_match.py
checks:
  - python -m pytest -q tests/aiplatform/test_hz_review_match.py
  - ruff check tests/aiplatform/test_hz_review_match.py
  - ruff format --check tests/aiplatform/test_hz_review_match.py
---
# Property tests for review matching

## Goal
Property tests for `diff_sha256`, `matches` and `may_move` in `src/aiplatform/development/review_requests.py`. Tests go in a new file `tests/aiplatform/test_hz_review_match.py`. Phase 11 hardening (decision 235): these modules parse outside input or guard the pipeline's rules, and local-agent code has crashed on hostile input before.

## Read
`sed -n 1,80p src/aiplatform/development/review_requests.py`.

## Do
About 10 tests: `diff_sha256` is 64 lower-case hex and equals `hashlib.sha256(diff).hexdigest()`; `matches` is True only when both the head commit and the diff hash match (generate pairs that differ in one byte or one hex digit); a head with a trailing newline or upper case does not match unless the docstring allows it; `may_move` follows the allowed transitions table for every pair of statuses (enumerate all pairs), and no status may move to itself unless allowed.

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
