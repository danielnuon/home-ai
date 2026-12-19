---
id: ig6-main
kind: feature
risk: R2
priority: 30
steps: 90
minutes: 60
data_class: public
depends_on: [ig5-step]
allowed_paths:
  - scripts/local-coder/integrator.py
  - tests/aiplatform/test_factory_integrator_main.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_integrator_main.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/integrator.py tests/aiplatform/test_factory_integrator_main.py
  - ruff format --check scripts/local-coder/integrator.py tests/aiplatform/test_factory_integrator_main.py
---
# Integrator: `red_main` and `main`

## Goal
Write the bodies of `red_main` and `main` in `scripts/local-coder/integrator.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. This task writes the last queue-written body in the file, so also delete the `_not_written` function and the `NoReturn` import if nothing else calls it.
Create `tests/aiplatform/test_factory_integrator_main.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/integrator.py` (constants and dataclasses).
- `sed -n '/^def red_main(/,$p' scripts/local-coder/integrator.py` (the function you write).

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
- In `main`, test with `monkeypatch` replacing the module's `GitHub`, `token_from_keychain` and `urllib_transport` names; never touch the network or keychain.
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
1. `red_main` with main's ci `"success"`: `([], False)`.
2. Main's ci `"failure"`, since_green `["m1", "m2"]`, both in the ledger's merges: `(["m2", "m1"], False)`.
3. Main's ci `"failure"`, one sha not in the ledger: `([], True)`.
4. `main([...])` with a status file of one ready task and a fake GitHub that merges: exit 0, ledger saved with one merge, stdout line `"t1: merge (all checks passed)"`.
5. A fake whose `open_pr` raises `GitHubError(500, "x")`: the line `"t1: x"` is printed, the next task still runs, exit 1.

## Done when
Every command under `checks` passes.
