---
id: r2b-model-time-tests
kind: tests
priority: 65
allowed_paths:
  - tests/aiplatform/test_operations_model_time.py
checks:
  - python -m pytest -q tests/aiplatform/test_operations_model_time.py
  - ruff check tests/aiplatform/test_operations_model_time.py
  - ruff format --check tests/aiplatform/test_operations_model_time.py
---
# Test the model-time share

## Goal
`model_time` in `src/aiplatform/operations/resources.py` (spec 8.11.7) computes engineering's
share of generation time. Test it in a new file
`tests/aiplatform/test_operations_model_time.py`. Do not change the module. (Split from r2.)

## How to work
- Read only lines 28-35 and 139-177 of `resources.py`. Nothing else.
- Helper: `def call(role, prefill, decode, when=T): return {"time": when.isoformat(), "role": role, "prefill_ms": prefill, "decode_ms": decode}`
  with `T = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)`.
- Keep each test short; run only the new test file; never print whole files.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (5):
1. `model_time([], T)`: `share_pct == 100`, both seconds 0, `at_risk` False.
2. `ENG-1` 1000+2000 ms and `KNW-2` 3000+3000 ms: engineering 3.0 s, other 6.0 s, share 33,
   `at_risk` True.
3. `lead:atlas` and `GATE-1` calls are left out on both sides.
4. A call 24 h 1 s before `T` is left out; one exactly 24 h before is counted.
5. Only engineering calls: share 100, `at_risk` False; share exactly 50 is not at risk.

## Edge cases (spec 8.9.6 rule 2)
- `dates-and-times.md`: D12 (test 4). `collections.md`: C1 (tests 1, 2).

## Do not
Change any file except the new test file.

## Done when
Every command under `checks` passes.
