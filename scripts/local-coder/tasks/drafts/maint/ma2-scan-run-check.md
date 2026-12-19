---
id: ma2-scan-run-check
kind: feature
priority: 35
steps: 50
minutes: 30
data_class: public
allowed_paths:
  - src/aiplatform/maintenance/scan.py
  - tests/aiplatform/test_maint_scan_run_check.py
depends_on:
  - ma1-scan-checks
checks:
  - python -m pytest -q tests/aiplatform/test_maint_scan_run_check.py
  - ruff check src/aiplatform/maintenance/scan.py tests/aiplatform/test_maint_scan_run_check.py
  - ruff format --check src/aiplatform/maintenance/scan.py tests/aiplatform/test_maint_scan_run_check.py
---
# Scan runner: invoke a check and parse findings

## Goal
Write the body of `run_check()` in `src/aiplatform/maintenance/scan.py` exactly as its docstring says.
The runner receives a `Check` and an injected `runner` callable, runs the check, and returns
`list[FindingRecord]`. A runner error (non-zero exit code) produces one record with rule
`"runner-error"`. Create `tests/aiplatform/test_maint_scan_run_check.py` with the tests below.

## Read only these
- `sed -n '/^def run_check(/,/^def to_request/p' src/aiplatform/maintenance/scan.py` (the run_check stub).
- `sed -n '/^class FindingRecord/,/^def /p' src/aiplatform/maintenance/findings.py` (FindingRecord fields).

## Rules
- Do not change any docstring, signature, constant or dataclass. In `run_check()` remove only the
  `_not_written(...)` line and replace with the implementation.
- Standard library only. No network, no new files other than the test file.
- The runner is called as `runner(check.argv, check.timeout_s)` and returns `(exit_code, output)`.
- On exit code 0: parse the output into `FindingRecord` instances using a per-tool parser.
- On non-zero exit code: return one `FindingRecord` with `rule="runner-error"`, `title` set to
  the check name, `detail` set to the output, and all other fields set to empty strings or
  `()` for evidence.
- The `FindingRecord` constructor takes: `repo`, `rule`, `category`, `title`, `detail`,
  `location`, `severity`, `confidence`, `blast_radius`, `effort`, `evidence`.
- For runner errors: `repo=""`, `rule="runner-error"`, `category="error"`, `title=check.name`,
  `detail=output`, `location=""`, `severity=0`, `confidence=0`, `blast_radius=0`, `effort=0`,
  `evidence=()`.

## Tests to write
1. A runner returning `(0, "")` with a ruff check gives an empty list.
2. A runner returning `(1, "error output")` gives one FindingRecord with `rule="runner-error"`.
3. The runner-error FindingRecord has `title` equal to the check name.
4. The runner-error FindingRecord has `detail` equal to the runner output.
5. The runner-error FindingRecord has `evidence == ()`.
6. The runner is called with exactly `check.argv` and `check.timeout_s`.
7. A runner returning `(0, "some output")` with a vulture check gives an empty list
   (vulture output parsing is stubbed; empty list for now).
8. `run_check` returns a list, never None.
9. The runner is called exactly once per `run_check` call.
10. A runner returning `(0, "line1\nline2\n")` with pytest gives an empty list
    (pytest output parsing is stubbed; empty list for now).
