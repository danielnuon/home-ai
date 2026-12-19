---
id: ig2-ledger
kind: feature
priority: 35
steps: 90
minutes: 60
data_class: public
risk: R2
depends_on: [ig1-github-client]
allowed_paths:
  - scripts/local-coder/integrator.py
  - tests/aiplatform/test_factory_integrator_ledger.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_integrator_ledger.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/integrator.py tests/aiplatform/test_factory_integrator_ledger.py
  - ruff format --check scripts/local-coder/integrator.py tests/aiplatform/test_factory_integrator_ledger.py
---
# Integrator ledger: stub `load_ledger` and `save_ledger`

## Goal
Write the bodies of ``load_ledger`` and ``save_ledger`` in
``scripts/local-coder/integrator.py``. Queue tasks ig1-ig4 write the bodies; the docstrings
and constants are the contract (pinned in ``test_factory_contracts.py``). Create
``tests/aiplatform/test_factory_integrator_ledger.py`` with the tests below.

## Read only these
- `sed -n '/^def load_ledger(/,/^def save_ledger(/p' scripts/local-coder/integrator.py` (the functions you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  ``tests/aiplatform/test_factory_contracts.py``). In each function you write, remove only the
  ``_ = (...)`` and ``_not_written(...)`` lines. Keep ``_not_written`` itself while another
  function in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- ``save_ledger`` must write to a temp file in the same directory, then ``os.replace``.
- ``load_ledger`` must handle a missing file by returning an empty ledger.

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
1. ``save_ledger`` then ``load_ledger`` on the same path returns the same dict.
2. The ledger dict has keys ``merges``, ``seeded``, ``prs`` with correct types.
3. ``load_ledger`` on a missing file returns ``{"merges": [], "seeded": [], "prs": {}}``.
4. ``save_ledger`` creates a temp file in the same directory (verify via ``os.listdir``).
5. ``save_ledger`` then ``load_ledger`` with a ledger containing one merge record returns it.
6. ``save_ledger`` then ``load_ledger`` with seeded list ``[True, False, True]`` returns it.
7. ``save_ledger`` then ``load_ledger`` with ``prs`` dict ``{"task-a": 1, "task-b": 2}`` returns it.
8. A ledger with 100 merge records loads and saves correctly (Hypothesis, ``max_examples=50``).
9. ``save_ledger`` on a non-existent directory raises ``FileNotFoundError``.
10. ``load_ledger`` on a file with invalid JSON raises ``json.JSONDecodeError``.

## Done when
Every command under `checks` passes.
