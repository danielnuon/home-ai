---
id: rp8-exact-hex
kind: fix
risk: R1
priority: 20
steps: 45
minutes: 30
data_class: public
depends_on: [rp6-comparison-plan]
allowed_paths:
  - scripts/local-coder/replay_cases.py
  - tests/aiplatform/test_rp8_exact_hex.py
checks:
  - python -m pytest -q tests/aiplatform/test_rp6_comparison_plan.py tests/aiplatform/test_rp8_exact_hex.py
  - ruff check scripts/local-coder/replay_cases.py tests/aiplatform/test_rp8_exact_hex.py
  - ruff format --check scripts/local-coder/replay_cases.py tests/aiplatform/test_rp8_exact_hex.py
---
# Refuse a commit id that ends in a newline

## Goal
In scripts/local-coder/replay_cases.py the patterns end in `$`, which also matches before a final newline, so `"a" * 40 + "\n"` passes as a commit id. Use `fullmatch` so only the exact hex string passes.

## Read only these
- `sed -n 1,38p scripts/local-coder/replay_cases.py`
- `sed -n 1,40p tests/aiplatform/test_rp6_comparison_plan.py`

## Do
1. Change the patterns to `[0-9a-f]{40}` and `[0-9a-f]{64}` and call `.fullmatch(...)` in `_validate_case`.
2. Create tests/aiplatform/test_rp8_exact_hex.py. Load the module as test_rp6_comparison_plan.py does. From ten valid cases, change the first case's base commit, reference commit and digest in turn by adding `"\n"`; each must raise ValueError. The unchanged ten cases must return ten entries.

## Done when
Every check passes in /work.
