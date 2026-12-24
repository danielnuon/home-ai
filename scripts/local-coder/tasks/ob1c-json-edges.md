---
id: ob1c-json-edges
kind: fix
risk: R2
priority: 4
steps: 40
minutes: 35
data_class: public
allowed_paths:
  - scripts/local-coder/outbox.py
  - tests/aiplatform/test_ob1c_json_edges.py
checks:
  - python -m pytest -q tests/aiplatform/test_ob1c_json_edges.py tests/aiplatform/test_ob1a_read_file.py tests/aiplatform/test_ob1b_checked_json.py tests/aiplatform/test_ob1_read_checked.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/outbox.py tests/aiplatform/test_ob1c_json_edges.py
  - ruff format --check scripts/local-coder/outbox.py tests/aiplatform/test_ob1c_json_edges.py
  - mypy --follow-imports=silent scripts/local-coder/outbox.py
  - pydoclint scripts/local-coder/outbox.py
---
# Queue: gaps in the check of an approval

## Goal
The review of ob1a, ob1b and ob1 found these in scripts/local-coder/outbox.py:
1. In `_checked_json`, a `version` of 5,000 digits raises Python's own ValueError about integer digits. The contract allows only our fixed words. `json.loads` must raise "not valid JSON" `from None` for every ValueError and RecursionError, except the "repeated key" of `_no_repeats`: define a private `class _RepeatedKeyError(ValueError)`, raise it in `_no_repeats`, and turn it into `ValueError("repeated key") from None` in `_checked_json`.
2. `os`, `stat`, `json` and `re` are imported inside functions. Move them to the top of the file and use `re`, not `_re`.
3. The last line of `read_checked` can never run. End with the "cancelled.json" case as a plain return.
Change nothing else.

## Tests
Create tests/aiplatform/test_ob1c_json_edges.py: plain test functions, at most 120 lines. Copy the `LOCAL_CODER` and `sys.path.insert` lines of tests/aiplatform/test_factory_contracts.py, then `import outbox`.
- A `version` of 5,000 digits: ValueError with exactly the text "not valid JSON", `type(error) is ValueError`, `__suppress_context__` True.
- A repeated key: exactly "repeated key", `type(error) is ValueError`, `__suppress_context__` True.
- A digest of 64 "a" and then "\n" inside the string, one of 65 digits, and the number 5 (`"digest": 5`): "wrong digest".
- `{ "digest" : "<64 a's>",  "version": 1 }` comes back compact and sorted, with one newline.

## Read only these
- `sed -n '/^from pathlib/,/^OUTBOX/p;/^def _read_text/,/^def collect/p' scripts/local-coder/outbox.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
