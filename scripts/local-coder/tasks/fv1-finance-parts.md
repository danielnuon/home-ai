---
id: fv1-finance-parts
kind: fix
priority: 50
allowed_paths:
  - src/aiplatform/personal/finance_view.py
  - tests/aiplatform/test_personal_finance_view_a.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_finance_view_a.py
  - ruff check src/aiplatform/personal/finance_view.py tests/aiplatform/test_personal_finance_view_a.py
  - ruff format --check src/aiplatform/personal/finance_view.py tests/aiplatform/test_personal_finance_view_a.py
  - mypy src/aiplatform/personal/finance_view.py
---
# Finance page: months, cash flow, import states

## Goal
`src/aiplatform/personal/finance_view.py` (decision 236): implement `months_ending`,
`cash_flow` and `import_states` exactly as their docstrings and the `CashFlow` and
`ImportState` docstrings say. Test them in a new file
`tests/aiplatform/test_personal_finance_view_a.py`. Leave `view` and `figure_rows` as stubs.

## How to work
- Read only `finance_view.py`, `tests/aiplatform/restricted_world.py`, and the `Figure`
  dataclass in `src/aiplatform/personal/figures.py` (`grep -n "class Figure" -A20`).
- Select rows with SQL; add amounts in Python. Never use float.
- Test setup: `from tests.aiplatform.restricted_world import world, account, txn, balance`.
  An import batch goes in with `r.insert("import_batches", {"account_id": ..., "source_file":
  "nov.csv", "source_sha256": "a" * 64, "format": "csv", "rows_read": 0, "rows_added": 0,
  "rows_duplicate": 0, "imported": "2026-11-30T10:00:00Z", "actor": "import"}, actor="import")`.
  Use a different `source_sha256` for each batch of one account.
- Keep `_not_written` and the `NoReturn` import: the other stubs still use them. Delete the
  `_ = (...)` lines of the functions you write.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 10). Expected values come from the data the test inserted, never from the
function under test.
1. `months_ending("2026-02", 3)` is `("2025-12", "2026-01", "2026-02")`; count 1 gives the
   month alone; `("2026-12", 13)` starts at `"2025-12"`.
2. `cash_flow` in: +300000 and +5000 in 2026-11 give money_in 305000, formula
   `"sum of 2 payments in"`, sources sorted `transactions:<id>`.
3. Out: -1200 and -800 give money_out 2000 (positive).
4. Excluded: a transaction on 2026-10-31 and one on 2026-12-01; a pair linked
   inter-principal (link with `with r.transaction():` and two `r.update` calls setting
   `inter_principal_link`, me -500 and mom +500); categories `"Transfer"` and `"TRANSFER"`.
5. Another principal's transactions never count; a principal with nothing gives two zero
   figures with no sources.
6. `import_states`: account with no batch is `"waiting"` with `last_imported` None;
   a batch 35 days before today is `"current"`, 36 days is `"due"`; with two batches the newer
   one's `imported` and `source_file` are used.
7. Only `domain = 'finance'` accounts appear (add an `"investing"` one with
   `r.insert("accounts", {..., "domain": "investing", ...})`), only the principal's, sorted by id.

## Edge cases (spec 8.9.6 rule 2)
- Month boundaries: last day in, the adjacent days out (test 4).
- Year boundary in `months_ending` (test 1).

## Do not
Change `view`, `figure_rows`, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
