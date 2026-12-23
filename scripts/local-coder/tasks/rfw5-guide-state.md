---
id: rfw5-guide-state
kind: feature
risk: R1
priority: 66
steps: 60
minutes: 40
data_class: public
depends_on: [rfw3-engine-guide]
allowed_paths:
  - src/control_center/build.py
  - tests/control_center/test_page_sources.py
  - docs/STATUS.md
  - tests/control_center/test_rfw5_guide_state.py
checks:
  - python -m pytest -q tests/control_center/test_rfw5_guide_state.py tests/control_center/test_page_sources.py
  - ruff check src/control_center/build.py tests/control_center/test_page_sources.py tests/control_center/test_rfw5_guide_state.py
  - ruff format --check src/control_center/build.py tests/control_center/test_page_sources.py tests/control_center/test_rfw5_guide_state.py
  - mypy --follow-imports=silent src/control_center/build.py
  - pydoclint src/control_center/build.py
---
# Wayfinder: open the Guide on the installed Brain

## Goal
With the real backend wired, the page state must follow.
- In src/control_center/build.py change the `/search` area's phase to "Phase 9 and stage W1 (spec v2 14)". Keep its description and paths.
- The installed Brain runs the "local" engine, but the page-state test builds the "standin" one, where the Guide stays on the mock. In tests/control_center/test_page_sources.py leave `EXPECTED` for that composition alone. Add one test that takes the `installed` backends, replaces `engine` with `EngineGuide(installed.engine, <fake library>, <fake ask>)` through `dataclasses.replace`, derives the states and expects "/search" to be "built" and `refusal("POST", "/guide/ask")` to be None.
- In docs/STATUS.md, in the Phase 2 row of the table, add one sentence: Wayfinder answers in the Guide panel from the public documents on the local model, read-only.

## Tests
Create tests/control_center/test_rfw5_guide_state.py:
One extra file for what is not in test_page_sources.py:
- the note of "/search" on the installed composition no longer says the Guide arrives with stage W1;
- `POST /api/v1/guide/ask` on the mock app still answers 200.

## Read only these
- `grep -n '"/search",' -B1 -A8 src/control_center/build.py`
- `sed -n '/^def installed/,/^def test_a_partly/p' tests/control_center/test_page_sources.py`
- `sed -n '/^class EngineGuide/,/    def guide_ask/p' src/control_center/backends/engine/guide.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
