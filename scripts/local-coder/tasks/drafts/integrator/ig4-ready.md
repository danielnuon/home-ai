---
id: ig4-ready
kind: feature
risk: R2
priority: 30
steps: 70
minutes: 40
data_class: public
depends_on: [ig3-ledger]
allowed_paths:
  - scripts/local-coder/integrator.py
  - tests/aiplatform/test_factory_ready.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_ready.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/integrator.py tests/aiplatform/test_factory_ready.py
  - ruff format --check scripts/local-coder/integrator.py tests/aiplatform/test_factory_ready.py
---
# Integrator: `ready` and `pr_text`

## Goal
Write the bodies of `ready` and `pr_text` in `scripts/local-coder/integrator.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave `step`, `red_main` and `main` alone.
Create `tests/aiplatform/test_factory_ready.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/integrator.py` (constants and dataclasses).
- `sed -n '/^def ready(/,/^def step(/p' scripts/local-coder/integrator.py` (the functions you write).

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
- The module imports its siblings by name: in tests, `sys.path.insert(0, str(_PATH.parent))` before loading it.
## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "integrator.py"
_SPEC = importlib.util.spec_from_file_location("integrator_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
ig = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ig
_SPEC.loader.exec_module(ig)
```

## Tests to write
1. A task with `state` review, `review` approve and all five fields gives one `Task` with those values.
2. `state` "running", `review` "changes", a missing `sha`, an empty `title`, and a non-string `risk` are each skipped.
3. Order is kept: three ready tasks come back in input order.
4. `pr_text(Task("abc", "Write it", "local/abc", "f" * 40, "R0"))` gives title `"abc: Write it"` and the three body lines exactly, joined by `"\n"`.
5. A 100-character title is cut so the whole PR title is exactly 72 characters.

## Done when
Every command under `checks` passes.
