---
id: mp1-brake
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
allowed_paths:
  - scripts/local-coder/merge_policy.py
  - tests/aiplatform/test_factory_brake.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_brake.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/merge_policy.py tests/aiplatform/test_factory_brake.py
  - ruff format --check scripts/local-coder/merge_policy.py tests/aiplatform/test_factory_brake.py
---
# Merge policy: write `brake`

## Goal
Write the bodies of `brake` in `scripts/local-coder/merge_policy.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave `decide` and `revert_plan` as they are (tasks mp2-mp3).
Create `tests/aiplatform/test_factory_brake.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/merge_policy.py` (constants and dataclasses).
- `sed -n '/^def brake(/,/^def decide(/p' scripts/local-coder/merge_policy.py` (the functions you write).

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
Helper: `rec(sha, risk="R1", tapped=False, reverted=False, escape=False)` builds a `MergeRecord` with `item="i"`. `good = [True] * 30`.
1. `brake([], [True] * 9)` -> `(True, "reviewer not yet measured")`.
2. `brake([], [True] * 20 + [False] * 10)` -> caught 20 of 30 is below 0.70 -> `(True, "reviewer caught 20 of 30 seeded defects")`; `[False] * 5 + [True] * 30` (only the last 30 count) -> `(False, "")`.
3. Clean R1 history with `good` -> `(False, "")`.
4. A reverted R1 `abcdef123` followed by 9 tapped clean R1 -> `(True, "R1 abcdef1 was reverted")`; with 10 -> `(False, "")`.
5. An escape R1 followed by 10 clean records that are NOT tapped -> still braked, reason `"... let a bug through"`.
6. Reverted and escape on the same record -> the "was reverted" reason.
7. A bad R1 record older than the last 20 R1 records -> `(False, "")`.
8. Bad R0 records never brake.
9. Two bad records: the reason names the latest one, and the 10 clean merges are counted after it.

## Done when
Every command under `checks` passes.
