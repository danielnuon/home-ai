---
id: bc2-canary-unused-argument
kind: fix
risk: R1
priority: 40
steps: 35
minutes: 25
data_class: public
depends_on: [bc1-canary-score]
allowed_paths:
  - src/aiplatform/inference/canary.py
  - tests/aiplatform/test_bc1_canary_score.py
checks:
  - python -m pytest -q tests/aiplatform/test_bc1_canary_score.py
  - ruff check src/aiplatform/inference/canary.py tests/aiplatform/test_bc1_canary_score.py
  - ruff format --check src/aiplatform/inference/canary.py tests/aiplatform/test_bc1_canary_score.py
  - mypy --follow-imports=silent src/aiplatform/inference/canary.py
  - pydoclint src/aiplatform/inference/canary.py
  - vulture --min-confidence 100 src/aiplatform/inference/canary.py
---
# Canary score: remove an unused argument

## Findings
- `vulture` fails on src/aiplatform/inference/canary.py: `_collect_results` never uses its argument `expected_ids`.
- No test covers a result that is not a two-item tuple.

## Goal
The earlier tasks bc1 create src/aiplatform/inference/canary.py; it is already in your checkout.

1. Remove the `expected_ids` parameter from `_collect_results`, and the second argument where `canary_score` calls it. Change nothing else in the file.
2. In tests/aiplatform/test_bc1_canary_score.py add a test parametrized over one malformed result: `("a", 1, 2)`, `["a", 1]` and `("a",)`. The other four results are valid. Each raises ValueError matching `"tuple"`.

## Read only these
- `sed -n '/^def _collect_results(/,$p' src/aiplatform/inference/canary.py`
- `sed -n 1,45p tests/aiplatform/test_bc1_canary_score.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
