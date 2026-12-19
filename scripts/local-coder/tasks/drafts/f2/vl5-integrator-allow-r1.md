---
id: vl5-integrator-allow-r1
kind: feature
priority: 35
steps: 50
minutes: 30
data_class: public
allowed_paths:
  - scripts/local-coder/integrator.py
  - tests/aiplatform/test_factory_integrator_allow_r1.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_integrator_allow_r1.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/integrator.py tests/aiplatform/test_factory_integrator_allow_r1.py
  - ruff format --check scripts/local-coder/integrator.py tests/aiplatform/test_factory_integrator_allow_r1.py
---
# Integrator: allow_r1 from config/factory/settings.json

## Goal
Make the integrator's ``allow_r1`` a setting read from ``config/factory/settings.json``
(spec v2 9.3.2). In ``integrator.main``, load the setting (default ``False``) and pass
it to ``step``. Add a helper function ``load_allow_r1``.

## Read only these
- `sed -n '/^def main(/,/^$/p' scripts/local-coder/integrator.py` (the main function).
- `sed -n '/^def step(/,/^def main(/p' scripts/local-coder/integrator.py` (the step function signature).

## Rules
- Add a constant ``SETTINGS_PATH = "config/factory/settings.json"`` with a docstring.
- Add a function ``load_allow_r1(path: str = SETTINGS_PATH) -> bool`` that reads the
  JSON file and returns the ``allow_r1`` value (default ``False`` when absent or file
  missing).
- In ``main``, call ``load_allow_r1()`` and pass the result as ``allow_r1`` to ``step``.
- Standard library only. No network in tests.
- Keep all existing docstrings and constants unchanged.

## Tests to write
Use ``importlib.util`` to load the module under test.
1. ``load_allow_r1`` with a mock file containing ``{"allow_r1": true}`` returns ``True``.
2. ``load_allow_r1`` with a mock file containing ``{"allow_r1": false}`` returns ``False``.
3. ``load_allow_r1`` with a mock file containing ``{}`` returns ``False``.
4. ``load_allow_r1`` with a non-existent file returns ``False``.
5. ``load_allow_r1`` with a mock file containing ``{"other": 1}`` returns ``False``.
6. ``load_allow_r1`` with a mock file containing ``{"allow_r1": 1}`` returns ``True`` (truthy).
7. ``load_allow_r1`` with a mock file containing ``{"allow_r1": 0}`` returns ``False``.
8. ``load_allow_r1`` with a mock file containing ``"not json"`` returns ``False``.
9. ``SETTINGS_PATH`` is a string equal to ``"config/factory/settings.json"``.
10. Property test: ``load_allow_r1`` always returns a bool.

## Done when
Every command under `checks` passes.
