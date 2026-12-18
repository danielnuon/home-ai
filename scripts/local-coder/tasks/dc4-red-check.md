---
id: dc4-red-check
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
depends_on: [dc3-protected-paths]
allowed_paths:
  - scripts/local-coder/diffcheck.py
  - tests/aiplatform/test_factory_red.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_red.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/diffcheck.py tests/aiplatform/test_factory_red.py
  - ruff format --check scripts/local-coder/diffcheck.py tests/aiplatform/test_factory_red.py
---
# Diff guards: write `red_ok`

## Goal
Write the bodies of `red_ok` in `scripts/local-coder/diffcheck.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. This task writes the last bodies in the file, so also delete the `_not_written` function and the `NoReturn` import.
Create `tests/aiplatform/test_factory_red.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/diffcheck.py` (constants and dataclasses).
- `sed -n '/^def red_ok(/,$p' scripts/local-coder/diffcheck.py` (the functions you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- Summary regex for counts: `(\d+) (failed|passed|errors?)`.
## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "diffcheck.py"
_SPEC = importlib.util.spec_from_file_location("diffcheck_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
dc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = dc
_SPEC.loader.exec_module(dc)
```

## Tests to write
1. `(1, "...\n===== 3 failed in 0.1s =====\n")` gives `(True, "3 failed on the base")`.
2. `(1, "== 2 failed, 1 passed in 0.2s ==")` gives `(False, "1 passed on the base")`.
3. `(1, "== 1 failed, 1 error in 0.2s ==")` gives `(False, "1 errors")`.
4. `(2, "== 1 error in 0.1s ==")` gives `(False, "exit 2, want 1")`.
5. `(0, "== 4 passed in 0.1s ==")` gives `(False, "exit 0, want 1")`.
6. `(5, "== no tests ran in 0.01s ==")` gives `(False, "exit 5, want 1")`.
7. `(1, "no summary here")` gives `(False, "no pytest summary")`.
8. Only the last summary line counts when output holds two.

## Done when
Every command under `checks` passes.
