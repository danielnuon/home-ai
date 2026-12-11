---
id: hz15-item-page-props
kind: test
priority: 80
depends_on: [wd1-item-page]
allowed_paths:
  - tests/control_center/test_hz_item_page.py
checks:
  - python -m pytest -q tests/control_center/test_hz_item_page.py
  - ruff check tests/control_center/test_hz_item_page.py
  - ruff format --check tests/control_center/test_hz_item_page.py
---
# Property tests for the item page

## Goal
Property tests for `to_item_detail` in `src/control_center/backends/engine/work_items.py`. Tests go in a new file `tests/control_center/test_hz_item_page.py`. Phase 11 hardening (decision 235): these modules parse outside input or guard the pipeline's rules, and local-agent code has crashed on hostile input before.

## Read
`sed -n 125,210p src/control_center/backends/engine/work_items.py` and the `detail` helper in `sed -n 1,45p tests/control_center/test_engine_item_page.py`.

## Do
About 8 tests over generated details: `history` has one event per stage entry in order; `gates` has one check per gate entry in order with names from `GATE_NAMES`; at most one gate is waiting because it is `not_reached`, and only the one closing the current stage; product and review are None and diff and transcripts empty; unknown statuses raise `KeyError`.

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
