---
id: hl4-next-action
kind: feature
priority: 35
steps: 35
minutes: 20
data_class: public
depends_on: [hl3-triage]
allowed_paths:
  - scripts/local-coder/heal.py
  - tests/aiplatform/test_factory_heal_next_action.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_heal_next_action.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/heal.py tests/aiplatform/test_factory_heal_next_action.py
  - ruff format --check scripts/local-coder/heal.py tests/aiplatform/test_factory_heal_next_action.py
---
# Self-healing: `next_action` function

## Goal
Write the body of `next_action(cause, lineage_repairs)` in `scripts/local-coder/heal.py`
exactly as its docstring says. This maps failure causes to actions and enforces the 2-repair
lineage cap. Create `tests/aiplatform/test_factory_heal_next_action.py` with the tests below.

## Read only these
- `sed -n '/^def next_action(/,/^def limits_ok(/p' scripts/local-coder/heal.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In the function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it.
- Standard library only. No network, no new files other than the test file.
- Cause-to-action mapping:
  - `steps` → `retry_more_steps`
  - `outside_paths` → `retry_with_files`
  - `no_change` → `retry_with_message`
  - `check_failed` → `retry_with_output`
  - `overflow` → `split`
  - `spec_error` → `repair_spec`
  - `infra` → `backoff`
- When `lineage_repairs >= 2`, always return `"park"` regardless of cause.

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
1. `next_action("steps", 0)` returns `"retry_more_steps"`.
2. `next_action("outside_paths", 0)` returns `"retry_with_files"`.
3. `next_action("no_change", 0)` returns `"retry_with_message"`.
4. `next_action("check_failed", 0)` returns `"retry_with_output"`.
5. `next_action("overflow", 0)` returns `"split"`.
6. `next_action("spec_error", 0)` returns `"repair_spec"`.
7. `next_action("infra", 0)` returns `"backoff"`.
8. `next_action("steps", 2)` returns `"park"`.
9. `next_action("infra", 5)` returns `"park"`.

## Done when
Every command under `checks` passes.
