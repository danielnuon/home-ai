---
id: hz10-forge-stateful
kind: test
priority: 81
depends_on: [fg4-forge-merge-archive-r2]
allowed_paths:
  - tests/aiplatform/test_hz_forge_stateful.py
checks:
  - python -m pytest -q tests/aiplatform/test_hz_forge_stateful.py
  - ruff check tests/aiplatform/test_hz_forge_stateful.py
  - ruff format --check tests/aiplatform/test_hz_forge_stateful.py
---
# Stateful test for the mock forge

## Goal
A stateful property test for `MockForge` in `src/aiplatform/development/forge.py`. Tests go in a new file `tests/aiplatform/test_hz_forge_stateful.py`. Phase 11 hardening (decision 235): these modules parse outside input or guard the pipeline's rules, and local-agent code has crashed on hostile input before.

## Read
`sed -n 40,223p src/aiplatform/development/forge.py`.

## Do
Write one `hypothesis.stateful.RuleBasedStateMachine` with rules for create_repo, push, open_pull, set_status, mirror_merged and archive (catch `ForgeError` where the docstring allows it), and invariants: an archived repository's branches never change; a merged pull request never goes back to open; pull numbers in a repository are unique and start at 1; an open pull's `head_commit` equals its head branch's commit; every status state is in `STATUS_STATES`. Add about 4 example tests for the invariants on their own. Use `settings(max_examples=50, stateful_step_count=30, deadline=None)`.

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
