---
id: hz08-review-store-props
kind: test
priority: 81
allowed_paths:
  - tests/aiplatform/test_hz_review_store.py
checks:
  - python -m pytest -q tests/aiplatform/test_hz_review_store.py
  - ruff check tests/aiplatform/test_hz_review_store.py
  - ruff format --check tests/aiplatform/test_hz_review_store.py
---
# Property tests for the review request store

## Goal
Property tests for `ReviewRequests` in `src/aiplatform/development/review_requests.py`. Tests go in a new file `tests/aiplatform/test_hz_review_store.py`. Phase 11 hardening (decision 235): these modules parse outside input or guard the pipeline's rules, and local-agent code has crashed on hostile input before.

## Read
`sed -n 1,60p src/aiplatform/development/review_requests.py` and the docstrings of `ReviewRequests.create`, `get`, `for_work_item` and `set_status` (`grep -n "    def " src/aiplatform/development/review_requests.py`, then `sed -n` each docstring only). For a database: `sed -n 1,40p tests/aiplatform/test_review_adversarial.py` shows the fixture to copy.

## Do
About 10 tests: ids are unique over many creates; a new request for the same work item supersedes the old open one if the docstring says so; `get` of an unknown id raises; illegal status moves raise and leave the row unchanged; `review_path` is kept when a later call passes None; a malformed commit (39 or 41 hex, upper case, trailing newline) is refused; Hypothesis-generated titles round-trip.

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
