---
id: hl5-limits-ok
kind: feature
priority: 35
steps: 40
minutes: 25
data_class: public
depends_on: [hl4-next-action]
allowed_paths:
  - scripts/local-coder/heal.py
  - tests/aiplatform/test_factory_heal_limits.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_heal_limits.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/heal.py tests/aiplatform/test_factory_heal_limits.py
  - ruff format --check scripts/local-coder/heal.py tests/aiplatform/test_factory_heal_limits.py
---
# Self-healing: `limits_ok` function

## Goal
Write the body of `limits_ok(cases, signature, now)` in `scripts/local-coder/heal.py` exactly
as its docstring says. This enforces the 3-attempts-per-signature-in-48h and 5-open-cases
limits. Create `tests/aiplatform/test_factory_heal_limits.py` with the tests below.

## Read only these
- `sed -n '/^def limits_ok(/,/^$/p' scripts/local-coder/heal.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In the function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it.
- Standard library only. No network, no new files other than the test file.
- Count cases with the same signature within 48 hours of `now`. If that count >= 3, return
  `False`.
- Count all open cases (all cases in the list). If that count >= 5, return `False`.
- Both conditions must pass for `True` to be returned.

## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "heal.py"
_SPEC = importlib.util.spec_from_file_location("heal_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
heal = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = heal
_SPEC.loader.exec_module(heal)
```

## Tests to write
1. `limits_ok([], "sig1", now)` returns `True` (no cases).
2. `limits_ok([{"signature": "sig1", "time": now - timedelta(hours=1)}], "sig1", now)` returns `True` (1 case, under 3).
3. `limits_ok([{"signature": "sig1", "time": now - timedelta(hours=1)}, {"signature": "sig1", "time": now - timedelta(hours=2)}, {"signature": "sig1", "time": now - timedelta(hours=3)}], "sig1", now)` returns `False` (3 cases in 48h).
4. `limits_ok([{"signature": "sig1", "time": now - timedelta(hours=1)}, {"signature": "sig1", "time": now - timedelta(hours=2)}, {"signature": "sig1", "time": now - timedelta(hours=47)}], "sig1", now)` returns `False` (3 cases in 48h).
5. `limits_ok([{"signature": "sig1", "time": now - timedelta(hours=49)}], "sig1", now)` returns `True` (1 case, but outside 48h window).
6. `limits_ok([{"signature": "s1", "time": now}, {"signature": "s2", "time": now}, {"signature": "s3", "time": now}, {"signature": "s4", "time": now}, {"signature": "s5", "time": now}], "s1", now)` returns `False` (5 open cases).
7. `limits_ok([{"signature": "s1", "time": now}, {"signature": "s2", "time": now}, {"signature": "s3", "time": now}, {"signature": "s4", "time": now}], "s1", now)` returns `True` (4 open cases, under 5).
8. `limits_ok([{"signature": "sig1", "time": now - timedelta(hours=1)}, {"signature": "sig1", "time": now - timedelta(hours=2)}, {"signature": "sig1", "time": now - timedelta(hours=3)}, {"signature": "s2", "time": now}], "sig1", now)` returns `False` (3 in 48h AND 4 total, both limits checked).
9. Hypothesis: for any list of cases with length < 5 and at most 2 matching-signature cases within 48h, `limits_ok` returns `True`. `max_examples=100`.

## Done when
Every command under `checks` passes.
