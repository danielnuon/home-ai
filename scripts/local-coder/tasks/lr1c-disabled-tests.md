---
id: lr1c-disabled-tests
kind: test
risk: R1
priority: 2
steps: 40
minutes: 25
data_class: public
depends_on: [lr1b-candidate-faults]
allowed_paths:
  - tests/aiplatform/test_lr1_candidates.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr1_candidates.py
  - python -m pytest -q tests/aiplatform/test_lr1_candidates.py -k test_disqualify
  - ruff check tests/aiplatform/test_lr1_candidates.py
  - ruff format --check tests/aiplatform/test_lr1_candidates.py
---
# Local reviewer tests: ten cases never run

## Goal
In tests/aiplatform/test_lr1_candidates.py the ten cases that must not be picked for review are switched off: `test_disqualify_cases.__test__ = False`, and nothing calls `_make_disqualify_tests`.

1. Delete the `__test__` line and `_make_disqualify_tests`. Put `@pytest.mark.parametrize("over", [pytest.param({...}, id="..."), ...])` with the same ten cases, in the same order, on `def test_disqualify(over: dict[str, object]) -> None:`. Its body is `assert lr.candidates([task("a", **over)], {}) == []`. Add `import pytest`.
2. `test_candidates_ties_newer_updated_first` compares "5" with "10" as text, so the older one comes first. Use real times: a "2026-01-01T00:00:00+00:00" and b "2026-01-02T00:00:00+00:00"; the result is `["b", "a"]`.

## Read only these
- `sed -n 1,25p tests/aiplatform/test_lr1_candidates.py`
- `sed -n '/disqualifying cases/,/frontier states/p' tests/aiplatform/test_lr1_candidates.py`
- `sed -n '/candidates: ties/,$p' tests/aiplatform/test_lr1_candidates.py`

## Boundaries
Only the listed path. No network, no new packages, only made-up values.

## Done when
All checks pass, and the second check says "10 passed".
