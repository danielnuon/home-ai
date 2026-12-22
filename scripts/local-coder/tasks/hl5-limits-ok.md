---
id: hl5-limits-ok
kind: feature
risk: R1
priority: 7
steps: 70
minutes: 45
data_class: public
depends_on: [hl4-next-action]
allowed_paths:
  - scripts/local-coder/heal.py
  - tests/aiplatform/test_hl5_limits_ok.py
checks:
  - python -m pytest -q tests/aiplatform/test_hl5_limits_ok.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/heal.py tests/aiplatform/test_hl5_limits_ok.py
  - ruff format --check scripts/local-coder/heal.py tests/aiplatform/test_hl5_limits_ok.py
  - mypy --follow-imports=silent scripts/local-coder/heal.py
  - pydoclint scripts/local-coder/heal.py
---
# Self-healing helpers: `limits_ok`

## Goal
Write the body of `limits_ok` in scripts/local-coder/heal.py, exactly as the docstring says. Delete only that function's `_ = ...` and `_not_written(...)` lines and its `# noqa: DOC502 ...` comment if it has one. Do not change any docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Standard library only. This is the last stub: after writing it, delete the `_not_written` function and drop `NoReturn` from the typing import.

Create tests/aiplatform/test_hl5_limits_ok.py. Load the module the way tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import heal`. Tests:
- No cases: True.
- Two cases for sig inside 48 h: True; three: False.
- Three cases for sig, one 48 h old exactly and two newer: True (the window is now - time < 48 h).
- A case dated after now counts.
- Four open cases for other signatures: True; five: False; five closed ("open": False) ones: True.
- Open cases for sig itself do not count toward MAX_OPEN (only its attempt count does).

## Read only these
- `sed -n 1,45p scripts/local-coder/heal.py`
- `sed -n '/^def limits_ok(/,/^def [a-z]/p' scripts/local-coder/heal.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
