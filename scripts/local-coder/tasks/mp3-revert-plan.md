---
id: mp3-revert-plan
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
depends_on: [mp2-decide]
allowed_paths:
  - scripts/local-coder/merge_policy.py
  - tests/aiplatform/test_factory_revert.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_revert.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/merge_policy.py tests/aiplatform/test_factory_revert.py
  - ruff format --check scripts/local-coder/merge_policy.py tests/aiplatform/test_factory_revert.py
---
# Merge policy: write `revert_plan`

## Goal
Write the bodies of `revert_plan` in `scripts/local-coder/merge_policy.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. This task writes the last bodies in the file, so also delete the `_not_written` function and the `NoReturn` import.
Create `tests/aiplatform/test_factory_revert.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/merge_policy.py` (constants and dataclasses).
- `sed -n '/^def revert_plan(/,$p' scripts/local-coder/merge_policy.py` (the functions you write).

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
1. `revert_plan([], {"a"})` -> `([], True)`.
2. `revert_plan(["a", "b", "c"], {"a", "b", "c", "z"})` -> `(["c", "b", "a"], False)`.
3. `revert_plan(["a", "x"], {"a"})` -> `([], True)`.
4. A single factory sha -> `(["a"], False)`.
5. The input list is not modified.
Property test (Hypothesis, `max_examples=200`): for lists of distinct short strings `s` and a set `f`, the result is either `(list(reversed(s)), False)` when `s` is non-empty and every item is in `f`, or `([], True)`.

## Done when
Every command under `checks` passes.
