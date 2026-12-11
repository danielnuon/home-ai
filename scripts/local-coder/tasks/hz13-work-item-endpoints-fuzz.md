---
id: hz13-work-item-endpoints-fuzz
kind: test
priority: 81
allowed_paths:
  - tests/aiplatform/test_hz_work_item_endpoints.py
checks:
  - python -m pytest -q tests/aiplatform/test_hz_work_item_endpoints.py
  - ruff check tests/aiplatform/test_hz_work_item_endpoints.py
  - ruff format --check tests/aiplatform/test_hz_work_item_endpoints.py
---
# Fuzz Brain's work-item commands

## Goal
Fuzz tests for `WorkItemOps` in `src/aiplatform/pipeline_engine/work_item_endpoints.py`. Tests go in a new file `tests/aiplatform/test_hz_work_item_endpoints.py`. Phase 11 hardening (decision 235): these modules parse outside input or guard the pipeline's rules, and local-agent code has crashed on hostile input before.

## Read
`sed -n 1,140p src/aiplatform/pipeline_engine/work_item_endpoints.py`. Copy the fixture from `sed -n 1,40p tests/aiplatform/test_work_item_endpoints.py`.

## Do
About 10 tests: `work.item.new` with any generated product, title and class either returns an id or raises `EndpointError`, never anything else; accepted titles are stripped, non-empty and at most `MAX_TITLE`; an invalid product slug and classes other than R0/R1 are refused; a created item starts at D0; pause, resume and cancel on unknown or generated ids raise `EndpointError`; every accepted command adds exactly one `owner_command` audit event and a refused one adds none.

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
