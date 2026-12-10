---
id: p6-rent-statement
kind: fix
priority: 45
max_attempts: 2
allowed_paths:
  - src/aiplatform/personal/rent.py
  - tests/aiplatform/test_personal_rent.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_rent.py
  - ruff check src/aiplatform/personal/rent.py tests/aiplatform/test_personal_rent.py
  - ruff format --check src/aiplatform/personal/rent.py tests/aiplatform/test_personal_rent.py
  - mypy src/aiplatform/personal/rent.py
---
# Rent-ledger statements computed in code

## Goal
`src/aiplatform/personal/rent.py` (spec 20.9 rental, 25.2, decision 232): implement
`rent_statement` exactly as its docstring says (replace the "Refusal" sentence in Returns with
a `Raises:` section), and test it in a new file `tests/aiplatform/test_personal_rent.py`.

## How to work
- Read only `rent.py`, `Figure` in `src/aiplatform/personal/figures.py` (its
  `__post_init__` rules), and `tests/aiplatform/restricted_world.py`.
- Expected values in tests come from the Python data you inserted, never from the function.
- Test setup: `from tests.aiplatform.restricted_world import world, account, txn, balance, lease, ledger`. Read `tests/aiplatform/restricted_world.py` (about 90 lines) for their signatures. `world()` gives a `Records` over an in-memory restricted store with principals `me`, `mom` and `dad`; `r.conn` is its connection.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, give its docstring a Google-style `Raises:` section.
- Delete the `_ = (...)` line in each function you write. When no stub in the file still calls `_not_written`, delete `_not_written` and the `NoReturn` import too.

## Do
Tests (about 9):
1. Lease for `mom` (`lease(r, "mom")`): charges for 2026-10 and 2026-11, one payment, one
   late fee, one credit: `charged`, `paid`, `balance` cents, labels, formulas, sorted sources
   (`"rent_ledger:<id>"`), and every figure's `principal == "mom"`.
2. `through="2026-10"` leaves out 2026-11 rows; `"2026-11"` includes them (boundary).
3. `deposit` and `deposit_return` rows change nothing.
4. Overpaid lease: balance negative.
5. A lease with no rows: three zero figures with no sources and `n` 0 in the formulas.
6. Two leases: rows of one never count for the other.
7. Unknown lease id raises `RentError`.
8. Principal separation (database): inserting a lease for `me` on `mom`'s unit raises
   `sqlite3.IntegrityError` (insert a unit with `r.insert("units", ...)` then a lease).
9. Hypothesis (`max_examples=100`): up to 25 rows (period 2026-01..2026-12, kind from all six,
   cents 1..500000) and a random `through`; compare all three figures with a plain-Python oracle.

## Do not
Change `Figure`, `RentStatement`, the kind tuples, any other file, or any signature.

## Done when
Every command under `checks` passes.
