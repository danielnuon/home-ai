---
id: ma1-scan-checks
kind: feature
priority: 35
steps: 40
minutes: 25
data_class: public
allowed_paths:
  - src/aiplatform/maintenance/scan.py
  - tests/aiplatform/test_maint_scan_checks.py
checks:
  - python -m pytest -q tests/aiplatform/test_maint_scan_checks.py
  - ruff check src/aiplatform/maintenance/scan.py tests/aiplatform/test_maint_scan_checks.py
  - ruff format --check src/aiplatform/maintenance/scan.py tests/aiplatform/test_maint_scan_checks.py
---
# Scan checks: return check definitions

## Goal
Write the body of `checks()` in `src/aiplatform/maintenance/scan.py` exactly as its docstring says.
This returns a `list[Check]` with frozen dataclass `Check(name, argv, timeout_s)` for ruff, mypy,
vulture, pytest (with `--reruns 1`), and pip-audit. The function must not run anything.
Create `tests/aiplatform/test_maint_scan_checks.py` with the tests below.

## Read only these
- `sed -n '/^@dataclass/,/^def checks/p' src/aiplatform/maintenance/scan.py` (the Check dataclass and checks stub).

## Rules
- Do not change any docstring, signature, constant or dataclass. In `checks()` remove only the
  `_not_written(...)` line and replace with the return value.
- Standard library only. No network, no new files other than the test file.
- The five checks are:
  1. `Check("ruff", ["ruff", "check", "src/"], 60)`
  2. `Check("mypy", ["mypy", "src/"], 120)`
  3. `Check("vulture", ["vulture", "src/"], 60)`
  4. `Check("pytest", ["pytest", "--reruns", "1", "-q"], 180)`
  5. `Check("pip-audit", ["pip-audit", "--json"], 60)`
- Each check's `argv` is a list of strings; `timeout_s` is an int.

## Tests to write
1. `checks()` returns exactly 5 items.
2. The names are `["ruff", "mypy", "vulture", "pytest", "pip-audit"]` in that order.
3. Each `Check` is frozen (immutable): assigning to `.name` raises `dataclasses.FrozenInstanceError`.
4. `pytest` check has `"--reruns"` and `"1"` in its `argv`.
5. `mypy` check has `timeout_s == 120`.
6. All `timeout_s` values are positive integers.
7. All `argv` lists are non-empty.
8. `ruff` check has `argv == ["ruff", "check", "src/"]`.
9. `pip-audit` check has `argv == ["pip-audit", "--json"]`.
10. `vulture` check has `timeout_s == 60`.
