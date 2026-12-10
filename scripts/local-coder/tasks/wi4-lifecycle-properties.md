---
id: wi4-lifecycle-properties
kind: tests
priority: 43
allowed_paths:
  - tests/aiplatform/test_development_lifecycle.py
checks:
  - python -m pytest -q tests/aiplatform/test_development_lifecycle.py
  - ruff check tests/aiplatform/test_development_lifecycle.py
  - ruff format --check tests/aiplatform/test_development_lifecycle.py
---
# Property tests for Pipeline B's stage order

## Goal
`src/aiplatform/development/lifecycle.py` (spec 17.3, 17.10, decision 234) is pure data and
functions. Write property and table tests for it in a new file
`tests/aiplatform/test_development_lifecycle.py`. Read only `lifecycle.py` (about 140 lines).

## Do
Tests (about 9), each with a one-line docstring:
1. Walking `next_stage(rc, None)`, then `next_stage(rc, s)` until None, gives exactly `path(rc)`
   for R0, R1 and R2.
2. Every stage of `path(rc)` is in `STAGES`, in the same relative order (Hypothesis not needed).
3. `GATES` has no duplicates and `set(GATE_AFTER) <= set(STAGES)`; D4 and D9 have no gate.
4. `STAGE_LEAD` has a role for every stage in `STAGES`.
5. Hypothesis: for any two classes `a, b` drawn from `RISK_CLASSES`,
   `may_raise(a, b) == (RISK_CLASSES.index(b) >= RISK_CLASSES.index(a))` and
   `may_raise(a, a)` is True; oracle: `sorted` order of the strings `"R0" < "R1" < "R2" < "R3"`.
   Use `@given(st.sampled_from(lifecycle.RISK_CLASSES), st.sampled_from(lifecycle.RISK_CLASSES))`
   with `@settings(max_examples=50)`.
6. `path`, `next_stage` and `implementation_gate` raise `lifecycle.RiskClassError` for `"R3"` and
   `"X"`; `next_stage("R0", "D2")` raises it too (D2 is not on the R0 path).
7. `implementation_gate` is `"G1"` for R0 and `"G4"` for R1 and R2, and that gate closes a stage
   that comes before D4 on the class's path.
8. `ACCEPTED_CLASSES == {"R0", "R1"}` and `WIP_STAGES` are exactly the stages from D4 to D7.
9. `next_stage(rc, path(rc)[-1]) is None` for every accepted class.

Imports: `from hypothesis import given, settings`, `from hypothesis import strategies as st`,
`from aiplatform.development import lifecycle`. Finish with `ruff format` and `ruff check --fix`.

## Do not
Change `lifecycle.py` or any other file.

## Done when
Every command under `checks` passes.
