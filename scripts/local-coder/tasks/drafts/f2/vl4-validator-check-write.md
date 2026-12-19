---
id: vl4-validator-check-write
kind: feature
priority: 35
steps: 50
minutes: 30
data_class: public
depends_on: [vl3-validator-read-fetch]
allowed_paths:
  - scripts/local-coder/validator.py
  - tests/aiplatform/test_factory_validator_check_write.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_validator_check_write.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/validator.py tests/aiplatform/test_factory_validator_check_write.py
  - ruff format --check scripts/local-coder/validator.py tests/aiplatform/test_factory_validator_check_write.py
---
# Validator: check_pages, write_validation, write_heal_evidence

## Goal
Write the bodies of `check_pages`, `write_validation`, and `write_heal_evidence` in
`scripts/local-coder/validator.py` exactly as their docstrings say.
`check_pages` verifies every page a merged item touched is not ``not_built``.
`write_validation` writes ``queue/validation.json``.
`write_heal_evidence` writes a heal evidence file on failure.

## Read only these
- `sed -n '/^def check_pages(/,/^def write_validation(/p' scripts/local-coder/validator.py`
- `sed -n '/^def write_validation(/,/^def write_heal_evidence(/p' scripts/local-coder/validator.py`
- `sed -n '/^def write_heal_evidence(/,/^def main(/p' scripts/local-coder/validator.py`

## Rules
- `check_pages`: for each merged item, look up each page in ``page_states`` by path
  and check the state is not ``"not_built"``. Return a list of failure dicts with
  ``item_id``, ``page``, and ``state``.
- `write_validation`: write a JSON file at ``VALIDATION_PATH`` with keys
  ``installed_commit``, ``origin_commit``, ``failures``, and ``ok``.
- `write_heal_evidence`: write a JSON file named ``{HEAL_EVIDENCE_PREFIX}<timestamp>.json``
  containing the failures list. Return the file path. Use ``datetime.datetime.utcnow()``
  for the timestamp.
- Standard library only. No network in tests.
- Remove the ``_not_written`` calls and ``_ = (...)`` lines.

## Tests to write
Use ``importlib.util`` to load the module under test.
1. ``check_pages`` with empty page_states and empty merged_items returns ``[]``.
2. ``check_pages`` with one page ``{"path": "src/a.py", "state": "ok"}`` and one item
   with that page returns ``[]``.
3. ``check_pages`` with one page ``{"path": "src/a.py", "state": "not_built"}`` and one
   item with that page returns ``[{"item_id": "t1", "page": "src/a.py", "state": "not_built"}]``.
4. ``check_pages`` with two items, one page not_built for the second item returns one failure.
5. ``check_pages`` with a page state ``"ok"`` for a page not in any item returns ``[]``.
6. ``write_validation`` with empty failures writes ``{"installed_commit": "abc", "origin_commit": "def", "failures": [], "ok": true}``.
7. ``write_validation`` with one failure writes ``{"installed_commit": "abc", "origin_commit": "def", "failures": [...], "ok": false}``.
8. ``write_heal_evidence`` with one failure writes a file and returns its path.
9. ``write_heal_evidence`` with empty failures writes a file and returns its path.
10. Property test: ``write_validation`` always writes a file with ``ok`` equal to ``len(failures) == 0``.

## Done when
Every command under `checks` passes.
