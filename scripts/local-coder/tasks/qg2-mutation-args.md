---
id: qg2-mutation-args
kind: feature
risk: R1
priority: 6
steps: 60
minutes: 40
data_class: public
depends_on: [qg1-gate-problems]
allowed_paths:
  - scripts/local-coder/gates.py
  - tests/aiplatform/test_qg2_mutation_args.py
checks:
  - python -m pytest -q tests/aiplatform/test_qg2_mutation_args.py tests/aiplatform/test_qg1_gate_problems.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/gates.py tests/aiplatform/test_qg2_mutation_args.py
  - ruff format --check scripts/local-coder/gates.py tests/aiplatform/test_qg2_mutation_args.py
  - mypy --follow-imports=silent scripts/local-coder/gates.py
  - pydoclint scripts/local-coder/gates.py
---
# Factory gates: `mutation_args`

## Goal
Write the body of `mutation_args` in scripts/local-coder/gates.py, exactly as its docstring says. This is the last stub: delete its `_ = ...` and `_not_written(...)` lines, then delete the `_not_written` function and the `NoReturn` import. Do not change any other docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Use `diffcheck.parse_diff` for the changed paths and `diffcheck.is_test_file` for test files.

Create tests/aiplatform/test_qg2_mutation_args.py (same sys.path line as test_qg1_gate_problems.py) with these tests, using hand-built diffs and made-up paths:
- kind "feature", a diff changing src/demo/a.py, allowed paths ["src/demo/a.py", "tests/demo/test_b.py", "tests/demo/test_a.py"]: returns exactly the documented list with "--tests" "python -m pytest -q -x tests/demo/test_a.py tests/demo/test_b.py", "--min" "0.8", "--timeout" "120" and the given out path.
- kind "fix" works the same; kinds "test", "docs" and "" give None.
- A diff that changes only docs/a.md, or only a .py file outside src/ and scripts/, gives None.
- A diff changing scripts/demo/a.py qualifies.
- No test file in allowed_paths gives None.

## Read only these
- `sed -n 1,90p scripts/local-coder/gates.py`
- `sed -n '/^def is_test_file/,/^    """$/p' scripts/local-coder/diffcheck.py`
- `sed -n '/^class FileDiff/,/^def /p' scripts/local-coder/diffcheck.py`
- `sed -n 1,20p tests/aiplatform/test_qg1_gate_problems.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
