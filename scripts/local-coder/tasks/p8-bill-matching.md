---
id: p8-bill-matching
kind: fix
priority: 45
max_attempts: 2
allowed_paths:
  - src/aiplatform/personal/bills.py
  - tests/aiplatform/test_personal_bills.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_bills.py
  - ruff check src/aiplatform/personal/bills.py tests/aiplatform/test_personal_bills.py
  - ruff format --check src/aiplatform/personal/bills.py tests/aiplatform/test_personal_bills.py
  - mypy src/aiplatform/personal/bills.py
---
# Close bill cases when their payment is imported

## Goal
`src/aiplatform/personal/bills.py` (spec 20.9, 25.2 "Bill matching", decision 232):
implement `match_bills` exactly as its docstring says, and test it and `expected_cents` in a
new file `tests/aiplatform/test_personal_bills.py`.

## How to work
- Read only `bills.py`, `tests/aiplatform/restricted_world.py`, `Records.transaction`,
  `Records.update` and `Records.now` in `src/aiplatform/personal/store.py`, and the
  `cases` table in `src/aiplatform/personal/schema.py` (search `CREATE TABLE cases`).
- Bill helper for tests (verbatim):

```python
def bill(r, principal: str, dollars: float, due: str | None) -> str:
    values = {
        "domain": "finance",
        "principal": principal,
        "title": "Water bill",
        "source": "email",
        "expected_amount": dollars,
        "due": due,
        "created": "2026-11-01T00:00:00Z",
        "updated": "2026-11-01T00:00:00Z",
    }
    return r.insert("cases", values, actor="PO-9")
```
- Test setup: `from tests.aiplatform.restricted_world import world, account, txn, balance, lease, ledger`. Read `tests/aiplatform/restricted_world.py` (about 90 lines) for their signatures. `world()` gives a `Records` over an in-memory restricted store with principals `me`, `mom` and `dad`; `r.conn` is its connection.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, give its docstring a Google-style `Raises:` section.
- Delete the `_ = (...)` line in each function you write. When no stub in the file still calls `_not_written`, delete `_not_written` and the `NoReturn` import too.

## Do
Tests (about 11):
1. `expected_cents`: 45.12→4512, 0.1→10, 19.995→2000, 100→10000, -3.5→-350.
2. A bill of 45.12 due 2026-11-20 and a payment of -4512 on 2026-11-18 for the same principal:
   matched; case `status == "done"` and `updated` is the clock time; transaction
   `matched_case_id` set; both changes have history rows.
3. Payment for another principal: not matched; case in `still_open`.
4. Amount off by one cent: not matched.
5. Date 16 days from due: not matched; 15 days: matched (boundary, both sides of due).
6. Two candidate payments: the one closer to due wins; tie: smaller id.
7. Two equal bills and one payment: the bill earlier in `(due, id)` order gets it; the other
   stays open.
8. A bill without `due` matches the earliest payment of its amount.
9. Done, cancelled and non-finance cases are never touched; an inter-principal-linked
   payment is never used.
10. Running twice matches nothing new the second time.
11. `r.undo_last()` after a match reverts the case status (newest change first).

## Do not
Change `expected_cents`, `BillResult`, any other file, or any signature.

## Done when
Every command under `checks` passes.
