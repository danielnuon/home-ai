---
id: ig3-ready
kind: feature
priority: 35
steps: 90
minutes: 60
data_class: public
risk: R2
depends_on: [ig2-ledger]
allowed_paths:
  - scripts/local-coder/integrator.py
  - tests/aiplatform/test_factory_integrator_ready.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_integrator_ready.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/integrator.py tests/aiplatform/test_factory_integrator_ready.py
  - ruff format --check scripts/local-coder/integrator.py tests/aiplatform/test_factory_integrator_ready.py
---
# Integrator ready: stub `ready`

## Goal
Write the body of ``ready`` in ``scripts/local-coder/integrator.py``. Queue tasks ig1-ig4
write the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). Create ``tests/aiplatform/test_factory_integrator_ready.py``
with the tests below.

## Read only these
- `sed -n '/^def ready(/,/^def pr_text(/p' scripts/local-coder/integrator.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  ``tests/aiplatform/test_factory_contracts.py``). In each function you write, remove only the
  ``_ = (...)`` and ``_not_written(...)`` lines. Keep ``_not_written`` itself while another
  function in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.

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
1. A task with ``status: "review"``, ``review: "approve"``, ``risk: "R1"`` is returned.
2. A task with ``status: "pending"`` is not returned.
3. A task with ``status: "review"``, ``review: "changes"`` is not returned.
4. A task with ``status: "review"``, ``review: "approve"`` but no ``risk`` field is not returned.
5. An empty list returns an empty list.
6. A mix of 10 tasks: 3 are ready, 7 are not; returns exactly the 3.
7. A task with ``risk: "R0"`` is returned (R0 items also have a risk field).
8. A task with ``risk: "R2"`` is returned.
9. A task missing the ``status`` key is not returned.
10. A task with ``status: "review"``, ``review: "approve"``, ``risk: "R1"`` and extra fields
    is returned with all its fields intact.

## Done when
Every command under `checks` passes.
