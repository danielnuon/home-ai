---
id: vl1-failures
kind: feature
risk: R2
priority: 30
steps: 70
minutes: 40
data_class: public
allowed_paths:
  - scripts/local-coder/validator.py
  - tests/aiplatform/test_factory_validator_failures.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_validator_failures.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/validator.py tests/aiplatform/test_factory_validator_failures.py
  - ruff format --check scripts/local-coder/validator.py tests/aiplatform/test_factory_validator_failures.py
---
# Validator: `failures`

## Goal
Write the bodies of `failures` in `scripts/local-coder/validator.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave the other functions alone.
Create `tests/aiplatform/test_factory_validator_failures.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/validator.py` (constants and dataclasses).
- `sed -n '/^def failures(/,/^def signature(/p' scripts/local-coder/validator.py` (the functions you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only (plus `hypothesis` in tests). No network, no new files other than the test file.
- Never edit `tests/aiplatform/test_factory_contracts.py`. If it fails, you changed a docstring,
  signature, constant or dataclass by accident: undo that change. Removing `_not_written` and the
  `NoReturn` import does not change the pinned contract.
- Read only the line ranges listed below; never `cat` a whole module or test file.

## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "validator.py"
_SPEC = importlib.util.spec_from_file_location("validator_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
vl = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = vl
_SPEC.loader.exec_module(vl)
```

## Tests to write
1. Good install: `failures("a" * 40, "a" * 40, [{"path": "/agents", "status": "built"}], ["/agents"])` is `[]`.
2. `installed=""` gives `["installed commit unknown"]` first.
3. Different shas give `"installed aaaaaaaaaaaa is not main bbbbbbbbbbbb"`.
4. A page with status `not_built` gives `"page /x shows as not built"`; `partial` is fine.
5. A page absent from `areas` gives `"page /y is not in Brain"`.
6. A page listed twice is reported once; order follows `pages`.

## Done when
Every command under `checks` passes.
