---
id: ig5-step
kind: feature
priority: 35
steps: 90
minutes: 60
data_class: public
risk: R2
depends_on: [ig4-pr-text]
allowed_paths:
  - scripts/local-coder/integrator.py
  - tests/aiplatform/test_factory_integrator_step.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_integrator_step.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/integrator.py tests/aiplatform/test_factory_integrator_step.py
  - ruff format --check scripts/local-coder/integrator.py tests/aiplatform/test_factory_integrator_step.py
---
# Integrator step: stub `step`

## Goal
Write the body of ``step`` in ``scripts/local-coder/integrator.py``. Queue tasks ig1-ig4
write the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). Create ``tests/aiplatform/test_factory_integrator_step.py``
with the tests below.

## Read only these
- `sed -n '/^def step(/,/^def main(/p' scripts/local-coder/integrator.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  ``tests/aiplatform/test_factory_contracts.py``). In each function you write, remove only the
  ``_ = (...)`` and ``_not_written(...)`` lines. Keep ``_not_written`` itself while another
  function in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- The ``step`` function uses the fake ``GitHub`` transport in tests.

## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "integrator.py"
_SPEC = importlib.util.spec_from_file_location("integrator_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
integ = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = integ
_SPEC.loader.exec_module(integ)
```

## Tests to write
Build a fake transport and a fake ``GitHub`` client. 1. ``step`` with a task whose branch
   has no open PR opens a new PR (transport returns 201) and returns ``Decision("merge", ...)``.
2. ``step`` with a task whose branch already has an open PR (transport returns 200) finds it
   and returns ``Decision("merge", ...)``.
3. ``step`` with CI state ``"pending"`` returns ``Decision("hold", "waiting for ci")``.
4. ``step`` with CI state ``"failure"`` returns ``Decision("hold", "waiting for ci")``.
5. ``step`` with CI state ``"success"`` and no protected hits returns ``Decision("merge", ...)``.
6. ``step`` with a protected path hit returns ``Decision("park", "protected path: needs an independent review")``.
7. ``step`` with brake on and R1 risk returns ``Decision("wait_owner", "quality brake is on")``.
8. ``step`` with daily cap reached returns ``Decision("hold", "daily merge cap reached")``.
9. ``step`` with decision ``"merge"`` records a ``MergeRecord`` in the ledger.
10. ``step`` with decision ``"merge"`` updates the ``prs`` dict in the ledger.

## Done when
Every command under `checks` passes.
