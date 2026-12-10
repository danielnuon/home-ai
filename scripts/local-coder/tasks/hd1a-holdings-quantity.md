---
id: hd1a-holdings-quantity
kind: fix
priority: 50
allowed_paths:
  - src/aiplatform/personal/finance_holdings.py
  - tests/aiplatform/test_personal_holdings_quantity.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_holdings_quantity.py
  - ruff check src/aiplatform/personal/finance_holdings.py tests/aiplatform/test_personal_holdings_quantity.py
  - ruff format --check src/aiplatform/personal/finance_holdings.py tests/aiplatform/test_personal_holdings_quantity.py
  - mypy src/aiplatform/personal/finance_holdings.py
---
# Holdings import: quantities

## Goal
In `src/aiplatform/personal/finance_holdings.py` implement `parse_quantity` exactly as its docstring says. Test it in a new file
`tests/aiplatform/test_personal_holdings_quantity.py`.

## How to work
- Read only `sed -n 1,78p src/aiplatform/personal/finance_holdings.py`. `StatementError` is
  `from aiplatform.personal.finance_import import StatementError` (a `ValueError`).
- A regex, then integer arithmetic; never `float`. Imports at the top of the module.
- Do not open any other file unless this spec names it. Do not list or search the repo.
- Write the test file in two or three parts (create, then append).
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.
- Keep `_not_written` and the `NoReturn` import (other stubs still use them). Delete the
  `_ = (...)` line of each function you write.

## Do (about 10 tests, `pytest.mark.parametrize` welcome)
1. `"12"` 12000000; `"0.5"` 500000; `" 1,234.000001 "` 1234000001; `"0"` 0; `"007"` 7000000.
2. Refused with `StatementError`: `""`, `" "`, `"-1"`, `"1.0000001"`, `"1e3"`, `"nan"`,
   `"inf"`, `"1.2.3"`, `"abc"`, `"."`, `"1."`.
3. Hypothesis (`from hypothesis import given, strategies as st`): for any `st.text()`,
   `parse_quantity` returns an int >= 0 or raises `StatementError`, nothing else.

## Do not
Change other functions, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
