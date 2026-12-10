---
id: p7-inter-principal
kind: fix
priority: 45
max_attempts: 2
allowed_paths:
  - src/aiplatform/personal/transfers.py
  - tests/aiplatform/test_personal_transfers.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_transfers.py
  - ruff check src/aiplatform/personal/transfers.py tests/aiplatform/test_personal_transfers.py
  - ruff format --check src/aiplatform/personal/transfers.py tests/aiplatform/test_personal_transfers.py
  - mypy src/aiplatform/personal/transfers.py
---
# Find and label money moved between principals

## Goal
`src/aiplatform/personal/transfers.py` (spec 20.4 "Money between principals", decision 232):
implement `find_pairs` and `link_pair` exactly as their docstrings say, and test them and
`label_transfers` in a new file `tests/aiplatform/test_personal_transfers.py`.

## How to work
- Read only `transfers.py`, `tests/aiplatform/restricted_world.py`, `Records.transaction`
  and `Records.update` in `src/aiplatform/personal/store.py`, and in
  `src/aiplatform/personal/schema.py` the trigger `inter_principal_link_check`.
- Select candidates with SQL joined to `accounts` for the principal; do the pairing in Python
  with `datetime.date.fromisoformat` for day differences.
- Test setup: `from tests.aiplatform.restricted_world import world, account, txn, balance, lease, ledger`. Read `tests/aiplatform/restricted_world.py` (about 90 lines) for their signatures. `world()` gives a `Records` over an in-memory restricted store with principals `me`, `mom` and `dad`; `r.conn` is its connection.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, give its docstring a Google-style `Raises:` section.
- Delete the `_ = (...)` line in each function you write. When no stub in the file still calls `_not_written`, delete `_not_written` and the `NoReturn` import too.

## Do
Tests (about 10). Accounts: `account(r, "me", "m1")`, `account(r, "mom", "p1")`,
`account(r, "dad", "d1")`, `account(r, "me", "m2")`.
1. `me` pays -5000 on 2026-11-03 and `mom` receives 5000 on 2026-11-04: one pair (out, in);
   after `label_transfers` both rows point at each other.
2. Same principal (`m1` to `m2`): no pair.
3. Amounts that differ by 1 cent: no pair.
4. Dates 4 days apart with `window_days=3`: no pair; 3 days apart: pair (boundary).
5. Two incoming candidates: the closer date wins; equal distance: the smaller id wins.
6. Each transaction in at most one pair: two outgoing -5000 and one incoming 5000 give one pair.
7. Already-linked transactions are not candidates; running `label_transfers` twice links
   nothing the second time.
8. `link_pair` on a same-principal pair raises `sqlite3.IntegrityError` and neither row
   is linked afterwards (rollback).
9. Each link writes history: `r.history("transactions", id)` has an update row for both sides.
10. Hypothesis (`max_examples=100`): random transactions on m1/p1/d1 (day 1-20, cents from
    {-5000, 5000, -1200, 1200}); after `label_transfers`, every linked row's partner links
    back, partners have different principals and opposite amounts, and no row is in two pairs.

## Edge cases (spec 8.9.6 rule 2)
- `collections.md`: C1 (no transactions: `[]`), C3 (ties, test 5).

## Do not
Change `label_transfers`, any other file, or any signature.

## Done when
Every command under `checks` passes.
