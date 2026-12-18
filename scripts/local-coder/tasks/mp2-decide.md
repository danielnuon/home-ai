---
id: mp2-decide
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
depends_on: [mp1-brake]
allowed_paths:
  - scripts/local-coder/merge_policy.py
  - tests/aiplatform/test_factory_decide.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_decide.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/merge_policy.py tests/aiplatform/test_factory_decide.py
  - ruff format --check scripts/local-coder/merge_policy.py tests/aiplatform/test_factory_decide.py
---
# Merge policy: write `decide`

## Goal
Write the bodies of `decide` in `scripts/local-coder/merge_policy.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave `revert_plan` as it is.
Create `tests/aiplatform/test_factory_decide.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/merge_policy.py` (constants and dataclasses).
- `sed -n '/^class Item/,/^def revert_plan(/p' scripts/local-coder/merge_policy.py` (the `Item` dataclass and the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.

## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "merge_policy.py"
_SPEC = importlib.util.spec_from_file_location("merge_policy_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mp = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mp
_SPEC.loader.exec_module(mp)
```

## Tests to write
Helper: `item(risk="R0", protected=False, gates=True, ci=True)`.
1. All good R0, braked, `allow_r1=False`, 0 merges -> `merge` "all checks passed" (the brake is for R1 only).
2. R2 -> `park`; R0 with `protected=True` -> `park`; R2 with failing gates still parks (order).
3. Gates failed -> `hold` "local gates not passed"; CI not green -> `hold` "waiting for ci".
4. R1 with `allow_r1=False` -> `wait_owner` "R1 auto-merge is off"; R1, allowed, braked -> "quality brake is on"; R1 allowed, not braked -> `merge`.
5. `merges_today=10` -> `hold` "daily merge cap reached"; 9 -> `merge`.
6. R1, not allowed, and `merges_today=10` -> `wait_owner` (owner rule comes before the cap).
7. Risk `"R3"` and `"r0"` raise `ValueError`.
8. Every returned action is in `ACTIONS`.

## Done when
Every command under `checks` passes.
