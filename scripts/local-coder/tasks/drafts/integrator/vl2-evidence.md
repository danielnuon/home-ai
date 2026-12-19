---
id: vl2-evidence
kind: feature
risk: R2
priority: 30
steps: 70
minutes: 40
data_class: public
depends_on: [vl1-failures]
allowed_paths:
  - scripts/local-coder/validator.py
  - tests/aiplatform/test_factory_validator_evidence.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_validator_evidence.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/validator.py tests/aiplatform/test_factory_validator_evidence.py
  - ruff format --check scripts/local-coder/validator.py tests/aiplatform/test_factory_validator_evidence.py
---
# Validator: `signature` and `evidence`

## Goal
Write the bodies of `signature` and `evidence` in `scripts/local-coder/validator.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave `main` alone.
Create `tests/aiplatform/test_factory_validator_evidence.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/validator.py` (constants and dataclasses).
- `sed -n '/^def signature(/,/^def main(/p' scripts/local-coder/validator.py` (the functions you write).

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
1. `signature("page /x shows as not built")` is 16 lowercase hex characters and equals `hashlib.sha256(b"validator:page /x shows as not built").hexdigest()[:16]`.
2. Two lines that differ only in a 12-character hex sha have the same signature; lines differing in a page path don't.
3. A 6-character hex run is not normalized (signatures differ).
4. `evidence(line, "c" * 40, "2026-12-19T03:00:00Z")` has exactly the eight keys with the values in the docstring.
5. A 5,000-character line is cut to 4,000 in `output` and kept whole in `first_error`.

## Done when
Every command under `checks` passes.
