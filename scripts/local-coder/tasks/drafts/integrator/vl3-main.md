---
id: vl3-main
kind: feature
risk: R2
priority: 30
steps: 70
minutes: 40
data_class: public
depends_on: [vl2-evidence]
allowed_paths:
  - scripts/local-coder/validator.py
  - tests/aiplatform/test_factory_validator_main.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_validator_main.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/validator.py tests/aiplatform/test_factory_validator_main.py
  - ruff format --check scripts/local-coder/validator.py tests/aiplatform/test_factory_validator_main.py
---
# Validator: `main`

## Goal
Write the bodies of `main` in `scripts/local-coder/validator.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. This task writes the last queue-written body in the file, so also delete the `_not_written` function and the `NoReturn` import if nothing else calls it.
Create `tests/aiplatform/test_factory_validator_main.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/validator.py` (constants and dataclasses).
- `sed -n '/^def main(/,$p' scripts/local-coder/validator.py` (the function you write).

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
- Tests `monkeypatch` the module's `COMMIT_FILE` and `BUILD_EXPORT` to files under `tmp_path`.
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
1. Good install: exit 0, `validation.json` has `ok` true and `failures` `[]`, no `heal/` files.
2. Behind main and one not-built page: exit 1, two files in `<queue>/heal/` named by signature, each valid evidence JSON; `validation.json` lists both lines.
3. Missing COMMIT file: the failure `"installed commit unknown"`.
4. Missing build export: every page is `"... is not in Brain"`.
5. Running twice with the same failures leaves the same two heal files (overwritten, not duplicated).

## Done when
Every command under `checks` passes.
