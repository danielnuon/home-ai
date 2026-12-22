---
id: fv9t-direct-dependency
kind: tests
risk: R0
priority: 6
steps: 50
minutes: 40
data_class: public
allowed_paths:
  - tests/aiplatform/test_fv9t_direct_dependency.py
checks:
  - python -m pytest -q tests/aiplatform/test_fv9t_direct_dependency.py
  - ruff check tests/aiplatform/test_fv9t_direct_dependency.py
  - ruff format --check tests/aiplatform/test_fv9t_direct_dependency.py
---
# Prove a tests task must name its interface task

## Goal
Create tests/aiplatform/test_fv9t_direct_dependency.py. Review finding: deleting the rule "tests depends directly on its interface" from `_bad_dep` in scripts/local-coder/verification.py breaks no test, because the only test for it also contains a cycle.
Load the module the way tests/aiplatform/test_split_graph.py does and copy its `_row` helper. Add these tests of `split_errors`:
- Rows interface i with no dependencies, tests t with no dependencies, code c depending on t: exactly ["dependency"].
- The same, but t depends on "external" only: exactly ["dependency"].
- The same, but t depends on i: exactly [].
- Two slices where the second slice's tests task depends on the FIRST slice's interface only: exactly ["dependency"].
None of these plans has a cycle. Do not change verification.py.

## Read only these
- `sed -n 1,22p tests/aiplatform/test_split_graph.py`
- `sed -n 180,200p scripts/local-coder/verification.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit tests/aiplatform/test_factory_contracts.py.

## Done when
All checks pass.
