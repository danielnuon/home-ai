---
id: p5-figures-networth
kind: fix
priority: 50
max_attempts: 2
depends_on: [p4-figures-spending]
allowed_paths:
  - src/aiplatform/personal/figures.py
  - tests/aiplatform/test_personal_figures_networth.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_figures_networth.py
  - ruff check src/aiplatform/personal/figures.py tests/aiplatform/test_personal_figures_networth.py
  - ruff format --check src/aiplatform/personal/figures.py tests/aiplatform/test_personal_figures_networth.py
  - mypy src/aiplatform/personal/figures.py
---
# Net worth computed in code

## Goal
`src/aiplatform/personal/figures.py` (spec 20.9, 25.2, decision 232): implement
`net_worth` exactly as its docstring says, and test it in a new file
`tests/aiplatform/test_personal_figures_networth.py`. Task p4 already wrote the other two
functions on this branch; do not change them.

## How to work
- Read only `net_worth` and `Figure` in `figures.py`, and `tests/aiplatform/restricted_world.py`.
- Expected values in tests come from the Python data you inserted, never from the function.
- Test setup: `from tests.aiplatform.restricted_world import world, account, txn, balance, lease, ledger`. Read `tests/aiplatform/restricted_world.py` (about 90 lines) for their signatures. `world()` gives a `Records` over an in-memory restricted store with principals `me`, `mom` and `dad`; `r.conn` is its connection.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, give its docstring a Google-style `Raises:` section.
- Delete the `_ = (...)` line in each function you write. When no stub in the file still calls `_not_written`, delete `_not_written` and the `NoReturn` import too.

## Do
Tests (about 8):
1. Two accounts for `me` with balances on several dates: the latest on or before `as_of`
   is used per account; `cents`, `label`, `formula` (`n` = 2), sorted `sources`
   (`"balances:<id>"`).
2. A balance dated after `as_of` is ignored; a balance dated exactly `as_of` is used.
3. A credit card balance stored negative lowers the total.
4. An account with no balance yet is left out of `n`.
5. No balances at all: zero, no sources, still a valid `Figure`.
6. Principal separation: `mom`'s balances never count for `me`.
7. Hypothesis (`max_examples=100`): up to 3 accounts, each with up to 6 (day, cents)
   balances in 2026-11; `as_of` a random day; compare with a plain-Python oracle.

## Do not
Change `spending_by_category`, `budget_vs_actual`, `Figure`, any other file, or any signature.

## Done when
Every command under `checks` passes.
