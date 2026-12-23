---
id: fw1-due-validation
kind: feature
risk: R2
priority: 6
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - scripts/local-coder/factory_pass.py
  - tests/aiplatform/test_fw1_due_validation.py
checks:
  - python -m pytest -q tests/aiplatform/test_fw1_due_validation.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/factory_pass.py tests/aiplatform/test_fw1_due_validation.py
  - ruff format --check scripts/local-coder/factory_pass.py tests/aiplatform/test_fw1_due_validation.py
  - mypy --follow-imports=silent scripts/local-coder/factory_pass.py
  - pydoclint scripts/local-coder/factory_pass.py
---
# Factory pass: decide when an install needs checking

## Goal
Write the body of `due_validation` in scripts/local-coder/factory_pass.py, exactly as its docstring says. Delete only that function's `_ = ...` and `_not_written(...)` lines and, where present, its `# noqa: DOC502 ...` comment. Leave `run` and `_not_written` alone.

## Tests
Create tests/aiplatform/test_fw1_due_validation.py. Load the module by path as `_load` does. Use tmp_path and a fake `git` that records its arguments.
- "" , a short id and upper-case hex as `installed` give None and never call git.
- validation.json with the same `installed` gives None; with another one, missing, broken JSON, a list, or a number in the field, it is due.
- When due, the first git call is the documented fetch; when not due, git is never called. A fetch raising OSError propagates.
- When the ancestor call succeeds the answer is `installed`, and rev-parse is not called.
- When it raises OSError the answer is what rev-parse returned.

## Read only these
- `sed -n '/^SWITCH/,/^def run/p' scripts/local-coder/factory_pass.py`
- `sed -n '/^def _load/,/^def _contract/p' tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
