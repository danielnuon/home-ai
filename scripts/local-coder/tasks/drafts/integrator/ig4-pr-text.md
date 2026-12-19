---
id: ig4-pr-text
kind: feature
priority: 35
steps: 90
minutes: 60
data_class: public
risk: R2
depends_on: [ig3-ready]
allowed_paths:
  - scripts/local-coder/integrator.py
  - tests/aiplatform/test_factory_integrator_pr_text.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_integrator_pr_text.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/integrator.py tests/aiplatform/test_factory_integrator_pr_text.py
  - ruff format --check scripts/local-coder/integrator.py tests/aiplatform/test_factory_integrator_pr_text.py
---
# Integrator PR text: stub `pr_text`

## Goal
Write the body of ``pr_text`` in ``scripts/local-coder/integrator.py``. Queue tasks ig1-ig4
write the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). Create ``tests/aiplatform/test_factory_integrator_pr_text.py``
with the tests below.

## Read only these
- `sed -n '/^def pr_text(/,/^def step(/p' scripts/local-coder/integrator.py` (the function you write).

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
1. A task with ``id: "task-a"``, ``title: "Add feature X"`` returns
   ``("task-a: Add feature X", "")``.
2. A task with ``id: "task-b"``, ``title: "Fix bug"``, ``criteria: "Given Y, when Z, then W"``
   returns a body containing the criteria.
3. A task with ``id: "task-c"``, ``title: "Refactor module"``, ``slices: ["slice 1", "slice 2"]``
   returns a body listing the slices.
4. A task with ``id: "task-d"``, ``title: "Empty title task"`` returns title
   ``"task-d: Empty title task"``.
5. A task with ``id: "task-e"``, ``title: "Task with special chars: <>&"`` returns the title
   with special chars preserved.
6. A task with ``id: "task-f"``, ``title: "Task"``, ``criteria: "Criterion 1\nCriterion 2"``
   returns a body with both criteria lines.
7. A task with ``id: "task-g"``, ``title: "Task"``, ``slices: []`` returns a body with no
   slice listing.
8. A task with ``id: "task-h"``, ``title: "Task"``, ``criteria: ""`` returns a body with no
   criteria section.
9. A task with ``id: "task-i"``, ``title: "Task"``, ``slices: ["slice 1"], ``criteria: "c1"``
   returns a body with both sections.
10. A task with ``id: "task-j"``, ``title: "Task"``, ``risk: "R2"`` returns the title with
    risk class noted.

## Done when
Every command under `checks` passes.
