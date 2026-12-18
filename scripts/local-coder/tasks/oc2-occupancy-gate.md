---
id: oc2-occupancy-gate
kind: feature
priority: 41
steps: 60
minutes: 30
data_class: public
depends_on: [oc1-occupancy-sample]
allowed_paths:
  - scripts/local-coder/occupancy.py
  - tests/aiplatform/test_occupancy_gate.py
checks:
  - python -m pytest -q tests/aiplatform/test_occupancy_gate.py tests/aiplatform/test_pivot_contracts.py
  - ruff check scripts/local-coder/occupancy.py tests/aiplatform/test_occupancy_gate.py
  - ruff format --check scripts/local-coder/occupancy.py tests/aiplatform/test_occupancy_gate.py
---
# Queue occupancy: write `gate_report`

## Goal
Write the body of `gate_report` in `scripts/local-coder/occupancy.py` exactly as its docstring
says. Then delete the now-unused `_not_written` function and the `NoReturn` import. Create
`tests/aiplatform/test_occupancy_gate.py` with about 8 tests.

## Read only these
- `grep -n "def gate_report" -B2 -A30 scripts/local-coder/occupancy.py`
- `grep -n "^MIN_ELIGIBLE\|^GATE_SHARE" scripts/local-coder/occupancy.py`
- `sed -n 1,12p tests/aiplatform/test_occupancy.py`, only to copy how the module is loaded.

## Rules
- Do not change docstrings, signatures or constants (pinned by
  `tests/aiplatform/test_pivot_contracts.py`). `eligible` and `sample` stay as they are.
- A value is an int only if `isinstance(v, int) and not isinstance(v, bool)`. Read `running`,
  `ready` and `eligible` from each line, and skip the line if any of them is missing or not an int.

## Tests to write
Use the constants (`occ.MIN_ELIGIBLE`, `occ.GATE_SHARE`), not literal numbers.
1. No lines: `{"active": 0, "busy": 0, "share": 0.0, "passes": False, "skipped": 0}`.
2. Idle lines (`running` 0, `ready` 0) are not active.
3. 10 active lines, 2 of them with `eligible == MIN_ELIGIBLE`: share 0.2, so it passes.
4. 10 active lines, 1 busy: it does not pass.
5. A busy line needs `eligible >= MIN_ELIGIBLE`; `MIN_ELIGIBLE - 1` is not busy.
6. A line missing `eligible`, a line with `"ready": "3"`, and a line with `"running": True`
   each count in `skipped` and nowhere else.
7. The share is rounded to 3 places (1 busy out of 3 active gives 0.333).
8. A generator of lines works.
Give every test a one-line docstring and `-> None`. Run `ruff format` on both files at the end.
