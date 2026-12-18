---
id: oc1-occupancy-sample
kind: feature
priority: 40
steps: 60
minutes: 30
data_class: public
allowed_paths:
  - scripts/local-coder/occupancy.py
  - tests/aiplatform/test_occupancy.py
checks:
  - python -m pytest -q tests/aiplatform/test_occupancy.py tests/aiplatform/test_pivot_contracts.py
  - ruff check scripts/local-coder/occupancy.py tests/aiplatform/test_occupancy.py
  - ruff format --check scripts/local-coder/occupancy.py tests/aiplatform/test_occupancy.py
---
# Queue occupancy: write `eligible` and `sample`

## Goal
Write the bodies of `eligible` and `sample` in `scripts/local-coder/occupancy.py` exactly as
their docstrings say. Leave `gate_report` and `_not_written` as they are, because task
oc2-occupancy-gate writes those. Create `tests/aiplatform/test_occupancy.py` with about 8 tests.

## Read only these
- `cat scripts/local-coder/occupancy.py` (about 100 lines).

## Rules
- Do not change docstrings, signatures or constants (pinned by
  `tests/aiplatform/test_pivot_contracts.py`). Remove only the `_ = (...)` and
  `_not_written(...)` lines inside the two functions you write.
- `sample` must read `ready` once (it may be a generator): `items = list(ready)`.

## Loading the module in tests
```python
import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "occupancy.py"
_SPEC = importlib.util.spec_from_file_location("occupancy_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
occ = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(occ)
```

## Tests to write
1. `{"job": "code", "data_class": "public", "burst": "allowed"}` is eligible.
2. A task with no `job` or `data_class` keys but `burst: "allowed"` is eligible (the defaults apply).
3. `burst` missing, `"denied"`, `True` or `"Allowed"` makes it not eligible.
4. `data_class` `"internal"`, `"restricted"` or `"unknown"` is not eligible.
5. `job` `"draft"` is not eligible.
6. `sample("2026-12-18T10:00:00+00:00", 2, [eligible_task, other_task])` equals
   `{"time": "2026-12-18T10:00:00+00:00", "running": 2, "ready": 2, "eligible": 1}`.
7. `sample` with a generator for `ready` counts it correctly.
8. `sample` with no ready tasks gives `ready` 0 and `eligible` 0.
Give every test a one-line docstring and `-> None`. Run `ruff format` on both files at the end.
