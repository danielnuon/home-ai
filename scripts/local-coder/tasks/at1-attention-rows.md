---
id: at1-attention-rows
kind: feature
risk: R2
priority: 7
steps: 65
minutes: 40
data_class: public
allowed_paths:
  - scripts/local-coder/attention.py
  - tests/aiplatform/test_at1_attention_rows.py
checks:
  - python -m pytest -q tests/aiplatform/test_at1_attention_rows.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/attention.py tests/aiplatform/test_at1_attention_rows.py
  - ruff format --check scripts/local-coder/attention.py tests/aiplatform/test_at1_attention_rows.py
  - mypy --follow-imports=silent scripts/local-coder/attention.py
  - pydoclint scripts/local-coder/attention.py
---
# Tell the Owner: the rows

## Goal
Write the bodies of `main_rows`, `install_row` and `item_rows` in scripts/local-coder/attention.py, exactly as their docstrings say. Import `validator` inside `install_row`. Delete only each function's `_ = ...` and `_not_written(...)` lines and, where present, the `# noqa: DOC502 ...` comment; keep `_not_written` for the other stubs.

## Tests
Create tests/aiplatform/test_at1_attention_rows.py.
Import the module as tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import attention`.
- `main_rows`: a case with step "fix" and one with "parked" give one row each with different ids and the texts of TEXTS; steps "rerun" and "revert" and None give []. Closed cases: reverted 6 days ago is there, 7 days ago exactly is not, not reverted is not; two come newest first; one without `closed`, one with a time without a zone and one with `reverted` 1 are skipped.
- `install_row`: each of the four shapes `validator.failures` can write (call it to make them) gives that text with a capital and a full stop. "page /x/../y shows as not built", a failure with a line break and "Traceback: secret" give the fixed text, and "secret" is nowhere in the row. ok True, no `failures`, [] and [3] give None.
- `item_rows`: only state "parked"; another note gives another id, the same note the same id; order kept.
- Every row has exactly the five keys, all strings.

## Read only these
- `sed -n '/^UNDONE_FOR/,/^def rows/p' scripts/local-coder/attention.py`
- `sed -n '/^def failures/,/^def evidence/p' scripts/local-coder/validator.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
