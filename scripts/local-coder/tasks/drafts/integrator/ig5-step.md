---
id: ig5-step
kind: feature
risk: R2
priority: 30
steps: 90
minutes: 60
data_class: public
depends_on: [ig4-ready, ig2-check-merge]
allowed_paths:
  - scripts/local-coder/integrator.py
  - tests/aiplatform/test_factory_step.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_step.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/integrator.py tests/aiplatform/test_factory_step.py
  - ruff format --check scripts/local-coder/integrator.py tests/aiplatform/test_factory_step.py
---
# Integrator: `step`

## Goal
Write the bodies of `step` in `scripts/local-coder/integrator.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave `red_main` and `main` alone.
Create `tests/aiplatform/test_factory_step.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/integrator.py` (constants and dataclasses).
- `sed -n '/^def step(/,/^def red_main(/p' scripts/local-coder/integrator.py` (the functions you write).
- `sed -n '/^def decide(/,/^def revert_plan(/p' scripts/local-coder/merge_policy.py` (the decision you call).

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
- Tests use a fake GitHub object (not a transport): a small class with `open_pr`, `pr_head`, `pr_files`, `check_state`, `merge` that return set values and record calls. Pass `patterns=["scripts/local-coder/integrator.py"]` style patterns and seeded `[True] * 10` unless a test needs otherwise.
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
Use `Task("t1", "T", "local/t1", "a" * 40, "R0")`, today `date(2026, 12, 19)`, an empty ledger with `seeded = [True] * 10`.
1. Head moved (`pr_head` returns `"b" * 40`): `Decision("hold", "branch changed after review")`, no `merge` call, PR recorded in `ledger["prs"]`.
2. CI pending: `("hold", "waiting for ci")`, no merge.
3. A protected file in the PR: `("park", ...)`, no merge, even with risk R0.
4. All good, R0: `merge` called once with `(n, "a" * 40)`; one merge record appended with the merge sha, `item == "t1"`, `owner_tapped False`, `date == "2026-12-19"`.
5. R1 with `allow_r1=False`: `("wait_owner", "R1 auto-merge is off")`, no merge.
6. Ten merges dated today already in the ledger: `("hold", "daily merge cap reached")`; ten dated yesterday: merges.
7. Risk `"R9"` raises `ValueError`.
8. Seeded results `[True] * 5` (brake on) with R1 and `allow_r1=True`: `("wait_owner", "quality brake is on")`.

## Done when
Every command under `checks` passes.
