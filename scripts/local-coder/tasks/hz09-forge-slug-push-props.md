---
id: hz09-forge-slug-push-props
kind: test
priority: 80
depends_on: [fg4-forge-merge-archive-r2]
allowed_paths:
  - tests/aiplatform/test_hz_forge_slug.py
checks:
  - python -m pytest -q tests/aiplatform/test_hz_forge_slug.py
  - ruff check tests/aiplatform/test_hz_forge_slug.py
  - ruff format --check tests/aiplatform/test_hz_forge_slug.py
---
# Property tests for slugs and push rules

## Goal
Property tests for `valid_slug`, `may_push`, `create_repo` and `push` in `src/aiplatform/development/forge.py`. Tests go in a new file `tests/aiplatform/test_hz_forge_slug.py`. Phase 11 hardening (decision 235): these modules parse outside input or guard the pipeline's rules, and local-agent code has crashed on hostile input before.

## Read
`sed -n 1,121p src/aiplatform/development/forge.py`.

## Do
About 10 tests: `valid_slug` agrees with an independent check (regex `[a-z][a-z0-9-]{2,31}`, no `--`, no trailing `-`, not retired) on generated text; a retired slug is never valid; `may_push` is False for every data class other than public and internal and for refs under each `UNPUSHED_PREFIXES` entry; `create_repo` refuses public repos, duplicate and invalid slugs; `push` refuses a commit that is not exactly 40 lower-case hex digits and an archived repository.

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
