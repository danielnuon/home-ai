---
id: p8a-bills-match
kind: fix
priority: 45
allowed_paths:
  - src/aiplatform/personal/bills.py
  - tests/aiplatform/test_personal_bills_a.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_bills_a.py
  - ruff check src/aiplatform/personal/bills.py tests/aiplatform/test_personal_bills_a.py
  - ruff format --check src/aiplatform/personal/bills.py tests/aiplatform/test_personal_bills_a.py
  - mypy src/aiplatform/personal/bills.py
---
# Close bill cases when their payment is imported

## Goal
`src/aiplatform/personal/bills.py` (spec 20.9, 25.2 "Bill matching", decision 232):
implement `match_bills` exactly as its docstring says, and test it and `expected_cents` in a
new file `tests/aiplatform/test_personal_bills_a.py`.

## How to work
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


## Context limit
An earlier run of this task ran out of context. Keep reads to what is listed, write the test file in two or three parts, and stop once the checks pass.
- Read `bills.py`, and in `store.py` only `Records.transaction`, `update` and `now` (use `grep -n "def " src/aiplatform/personal/store.py` and `sed -n`). Do not read `schema.py`; the `cases` columns you need are in the `bill` helper above.

## Do
Tests (about 7):
1. `expected_cents`: 45.12→4512, 0.1→10, 19.995→2000, 100→10000, -3.5→-350.
2. A bill of 45.12 due 2026-11-20 and a payment of -4512 on 2026-11-18 for the same principal:
   matched; case `status == "done"` and `updated` is the clock time; transaction
   `matched_case_id` set; both changes have history rows.
3. Payment for another principal: not matched; case in `still_open`.
4. Amount off by one cent: not matched.
5. Date 16 days from due: not matched; 15 days: matched (boundary, both sides of due).
6. Running twice matches nothing new the second time.

## Do not
Change `expected_cents`, `BillResult`, any other file, or any signature.

## Done when
Every command under `checks` passes.
