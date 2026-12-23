---
id: rw1b-kv-rule-test
kind: fix
risk: R2
priority: 1
steps: 30
minutes: 25
data_class: public
depends_on: [rw1-strong-window]
allowed_paths:
  - src/aiplatform/inference/lock.py
  - tests/aiplatform/test_rw1_strong_window.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw1_strong_window.py tests/aiplatform/test_inference_lock_arbiter.py
  - ruff check src/aiplatform/inference/lock.py tests/aiplatform/test_rw1_strong_window.py
  - ruff format --check src/aiplatform/inference/lock.py tests/aiplatform/test_rw1_strong_window.py
  - mypy --follow-imports=silent src/aiplatform/inference/lock.py
---
# Model pool: test the KV rule for a strong model

## Findings
1. `test_kv_bytes_strong_model_only` still passes when `name in (...)` in `kv_bytes` becomes `name not in (...)`: every family in the test lock has the same context, so any family gives the same number.
2. `kv_bytes` now returns 0 for a model that is not in the catalog. It raised `KeyError` before. A misspelled model must not count as free memory.

## Goal
1. src/aiplatform/inference/lock.py, `kv_bytes`: replace the lines from `entry = lock.catalog.get(name)` to the end of the function with `return longest * lock.catalog[name].kv_bytes_per_token`. Change nothing else.
2. tests/aiplatform/test_rw1_strong_window.py, replace only `test_kv_bytes_strong_model_only` with two tests:
   - `test_kv_bytes_counts_a_strong_model`: take `_make_review_lock()`, then set `lock.assignments[Family.REVIEW] = Assignment("conv", strong_model="coder", context_target=50_000)`. Assert `lock.context_for(Family.REVIEW) == 50_000`, that no other family in `lock.assignments` has that context, and `kv_bytes(lock, "coder") == 50_000 * lock.catalog["coder"].kv_bytes_per_token`. The product must be greater than 0.
   - `test_kv_bytes_of_a_model_nobody_uses`: with `_make_review_lock()`, `"small" in lock.catalog` and `kv_bytes(lock, "small") == 0`, because no family names `small` (REASON also names `coder`). `kv_bytes(lock, "nonexistent")` raises `KeyError`.

## Read only these
- `sed -n '/^def kv_bytes/,/^def footprint/p' src/aiplatform/inference/lock.py`
- `sed -n '/^class Assignment/,/^@dataclass/p' src/aiplatform/inference/lock.py`
- `sed -n '1,22p;/^def test_kv_bytes/,/^def test_load/p' tests/aiplatform/test_rw1_strong_window.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
