---
id: vl2-validator-stub
kind: feature
priority: 35
steps: 50
minutes: 30
data_class: public
allowed_paths:
  - scripts/local-coder/validator.py
  - tests/aiplatform/test_factory_validator_stub.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_validator_stub.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/validator.py tests/aiplatform/test_factory_validator_stub.py
  - ruff format --check scripts/local-coder/validator.py tests/aiplatform/test_factory_validator_stub.py
---
# Validator: write the stub file

## Goal
Write the stub file `scripts/local-coder/validator.py` with full docstrings and
`_not_written("<task id>")` bodies. This is the post-install validator (spec v2 9.3.2).
The stub defines constants, helper functions, and `main`.

## Read only these
- `sed -n '1,90p' scripts/local-coder/review_job.py` (model interface stub: module docstring,
  constants with docstrings, `_not_written`, one stubbed function with Args/Returns/Raises).
- `sed -n '1,90p' scripts/local-coder/integrator.py` (another model: constants, stubs, main).

## Rules
- Module docstring: describe the validator's purpose, reference spec v2 9.3.2, note
  that queue tasks vl1-vl7 write the bodies.
- Constants: `COMMIT_PATH`, `BRAIN_API`, `VALIDATION_PATH`, `HEAL_EVIDENCE_PREFIX`
  each with a docstring.
- `_not_written(task: str) -> NoReturn` with Args/Returns/Raises docstring.
- Functions: `read_installed_commit`, `fetch_page_states`, `load_merged_items`,
  `check_pages`, `write_validation`, `write_heal_evidence`, `main`.
- Each function has a full docstring with Args, Returns, and Raises (where applicable).
- Every body is `_not_written("<task id>")` with the correct task id.
- Standard library only. No network in the stub.

## Tests to write
Import the module via `importlib.util` and check:
1. Module docstring is non-empty and mentions "validator" and "spec v2 9.3.2".
2. All four constants exist and are strings.
3. `_not_written` raises `NotImplementedError` with the task id in the message.
4. `read_installed_commit` has a docstring with Args and Returns.
5. `fetch_page_states` has a docstring with Args and Returns.
6. `load_merged_items` has a docstring with Args and Returns.
7. `check_pages` has a docstring with Args and Returns.
8. `write_validation` has a docstring with Args.
9. `write_heal_evidence` has a docstring with Args and Returns.
10. `main` has a docstring with Args.

## Done when
Every command under `checks` passes.
