---
id: mt5b-scan-batch-name
kind: fix
risk: R1
priority: 40
steps: 40
minutes: 30
data_class: public
depends_on: [mt5-normalized-scans]
allowed_paths:
  - src/aiplatform/jobs/scan_batch.py
  - tests/aiplatform/test_mt5_normalized_scans.py
checks:
  - python -m pytest -q tests/aiplatform/test_mt5_normalized_scans.py
  - python -c "import inspect; from aiplatform.jobs import scan_batch as s; assert list(inspect.signature(s.scan_batch).parameters) == ['run']; assert not hasattr(s, 'run')"
  - ruff check src/aiplatform/jobs/scan_batch.py tests/aiplatform/test_mt5_normalized_scans.py
  - ruff format --check src/aiplatform/jobs/scan_batch.py tests/aiplatform/test_mt5_normalized_scans.py
  - mypy --follow-imports=silent src/aiplatform/jobs/scan_batch.py
  - pydoclint src/aiplatform/jobs/scan_batch.py
---
# Scan batch: the agreed name, and tests that check every tool

## Goal
The behaviour in src/aiplatform/jobs/scan_batch.py is right, but two later tasks (rfm3, rfm5) call `scan_batch(run)`, and the function is named `run(check_runner)`.
1. Rename the function `run` to `scan_batch` and its parameter `check_runner` to `run`, in the code and in its docstring. Keep no alias.
2. In its docstring, replace the `Raises:` section with one plain sentence before `Args:`: "Any other exception from ``run`` propagates."

## Tests
In tests/aiplatform/test_mt5_normalized_scans.py:
- Import `FindingRecord` from aiplatform.maintenance.findings, and `Check`, `checks` and `scan_batch` from aiplatform.jobs.scan_batch. Call `scan_batch` everywhere.
- Five tests only assert `"ruff" in untrustworthy`. Assert the whole tuple instead: `tuple(check.name for check in checks())`.
- In `test_bool_exit_code_is_untrustworthy` and `test_float_exit_code_is_untrustworthy`, let the runner return one finding with the bad exit code, and assert that no finding is kept. Add the same case for exit code `False`.
- New: the runner records each check it gets. The record equals `list(checks())`, also when the first check raises OSError.
- New: two records with the same rule and place but another title and detail count as one, and the first is kept.
- New: when the runner raises `OSError("made-up marker")`, "made-up marker" is not in `repr(scan_batch(...))`.
- Delete `test_no_findings_anywhere`; `test_zero_exit_no_findings_is_ok` checks the same.

## How to work
Make each edit with `sed` or a small python3 replace script. Never rewrite a whole file with `cat >`.

## Read only these
- `sed -n '/^def _is_bad_exit/,$p' src/aiplatform/jobs/scan_batch.py`
- tests/aiplatform/test_mt5_normalized_scans.py

## Boundaries
Only the listed paths. Change no behaviour. No network, no new packages, only made-up values.

## Done when
All checks pass.
