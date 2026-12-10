---
id: p8b-bills-tests
kind: fix
priority: 45
depends_on: [p8a-bills-match]
allowed_paths:
  - src/aiplatform/personal/bills.py
  - tests/aiplatform/test_personal_bills_b.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_bills_b.py
  - ruff check src/aiplatform/personal/bills.py tests/aiplatform/test_personal_bills_b.py
  - ruff format --check src/aiplatform/personal/bills.py tests/aiplatform/test_personal_bills_b.py
  - mypy src/aiplatform/personal/bills.py
---
# Close bill cases when their payment is imported

## Goal
The function under test is already written by the task this one depends on. Add the tests below in the new test file named under `checks`.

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


## Context limit
An earlier run of this task ran out of context. Keep reads to what is listed, write the test file in two or three parts, and stop once the checks pass.
- `match_bills` is already written; only add tests (fix it only if a test shows it breaks its docstring). Do not read the p8a test file.

## Do
Tests (about 6):
1. Two candidate payments: the one closer to due wins; tie: smaller id.
2. Two equal bills and one payment: the bill earlier in `(due, id)` order gets it; the other
   stays open.
3. A bill without `due` matches the earliest payment of its amount.
4. Done, cancelled and non-finance cases are never touched; an inter-principal-linked
   payment is never used.
5. `r.undo_last()` after a match reverts the case status (newest change first).


## Do not
Change `expected_cents`, `BillResult`, any other file, or any signature.

## Done when
Every command under `checks` passes.
