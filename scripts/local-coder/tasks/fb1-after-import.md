---
id: fb1-after-import
kind: feature
risk: R2
priority: 8
steps: 60
minutes: 40
data_class: public
allowed_paths:
  - src/aiplatform/operations/finance_import_child.py
  - tests/aiplatform/test_fb1_after_import.py
checks:
  - python -m pytest -q tests/aiplatform/test_fb1_after_import.py tests/aiplatform/test_finance_import_brain.py tests/aiplatform/test_personal_transfers.py
  - ruff check src/aiplatform/operations/finance_import_child.py tests/aiplatform/test_fb1_after_import.py
  - ruff format --check src/aiplatform/operations/finance_import_child.py tests/aiplatform/test_fb1_after_import.py
  - mypy --follow-imports=silent src/aiplatform/operations/finance_import_child.py
  - pydoclint src/aiplatform/operations/finance_import_child.py
---
# Finance: match transfers and bills after an import

## Goal
`transfers.label_transfers` and `bills.match_bills` are finished, but nothing calls them, so money moved between two people's accounts counts as income and spending, and a paid bill stays open. In `import_for_page` of src/aiplatform/operations/finance_import_child.py, after the import's `with records.transaction():` block has ended and only when it succeeded, call a private function `_tidy(records)` that runs, in this order:
1. `label_transfers(records, actor="import")`
2. `match_bills(records, actor="import")`
Transfers go first: a labeled transfer is never a bill's payment. Each call has its own `try`; `RecordError` and `sqlite3.Error` are swallowed, because the statement itself is already stored and the next import tries again. Never print or log anything about it. The answer to Brain keeps its four keys. Say in the docstring of `import_for_page` that both run after the import.

## Tests
Create tests/aiplatform/test_fb1_after_import.py.
Use the `request` and `rows` helpers of tests/aiplatform/test_finance_import_brain.py (import them from tests.aiplatform.test_finance_import_brain).
- An import for one principal with -250.00 and then one for another with +250.00 a day later: after the second, both transactions point at each other in `inter_principal_link`, and `finance_view.cash_flow` counts neither.
- An open bill (`cases` row, domain finance, `expected_amount` 80.0, a due date) and an import with -80.00 within 15 days: the case is done and the transaction has its `matched_case_id`.
- The same amount as a transfer and as a bill: the transfer is labeled and the bill stays open.
- `label_transfers` patched to raise RecordError: the answer is the same as without, the statement's rows are stored, and `match_bills` still ran. The same with `match_bills` raising sqlite3.IntegrityError.
- A refused import (the same file twice) runs neither: patch both to record calls.
- The answer has exactly the keys account_id, rows_read, rows_added and rows_duplicate.

## Read only these
- `sed -n '/^def import_for_page/,/^def main/p' src/aiplatform/operations/finance_import_child.py`
- `sed -n '/^import /p;/^from /,/^)/p' src/aiplatform/operations/finance_import_child.py`
- `sed -n '/^def label_transfers/,$p' src/aiplatform/personal/transfers.py`
- `sed -n '/^def match_bills/,/^    """$/p' src/aiplatform/personal/bills.py`
- `sed -n 1,75p tests/aiplatform/test_finance_import_brain.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
