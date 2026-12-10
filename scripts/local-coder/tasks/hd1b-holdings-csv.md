---
id: hd1b-holdings-csv
kind: fix
priority: 51
depends_on: [hd1a-holdings-quantity]
allowed_paths:
  - src/aiplatform/personal/finance_holdings.py
  - tests/aiplatform/test_personal_holdings_parse.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_holdings_parse.py
  - ruff check src/aiplatform/personal/finance_holdings.py tests/aiplatform/test_personal_holdings_parse.py
  - ruff format --check src/aiplatform/personal/finance_holdings.py tests/aiplatform/test_personal_holdings_parse.py
  - mypy src/aiplatform/personal/finance_holdings.py
---
# Holdings import: the CSV file

## Goal
In `src/aiplatform/personal/finance_holdings.py` implement `parse_holdings_csv` exactly as its docstring and the dataclass
docstrings say. Test it in a new file `tests/aiplatform/test_personal_holdings_parse.py`.

## How to work
- Read only `sed -n 1,102p src/aiplatform/personal/finance_holdings.py`. Use the existing `parse_quantity`. Cost basis uses
  `from aiplatform.personal.finance_csv import parse_amount` (`parse_amount(text) -> int`
  cents, raises `StatementError`). `StatementError` is in `aiplatform.personal.finance_import`.
- Every refusal is `StatementError(f"line {n}: ...")`; no other exception may escape for any
  input text (catch `csv.Error`).
- Do not open any other file unless this spec names it. Do not list or search the repo.
- Write the test file in two or three parts (create, then append).
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.
- Keep `_not_written` and the `NoReturn` import (other stubs still use them). Delete the
  `_ = (...)` line of each function you write.

## Do (about 10 tests)
1. A 3-row file in order, with `source_row` 2, 3, 4; tickers upper-cased and stripped
   (`" brk.b "` becomes `"BRK.B"`); cost basis `"$1,234.56"` is 123456; an empty cost-basis
   cell is None.
2. `HoldingColumns(cost_basis=None)`: a file without that column parses, every cost basis None.
3. Refused with the line number: missing Symbol or Quantity header; a row with an extra cell;
   a row with a missing cell; ticker `"BAD TICKER"` (space), `""` or 13 characters; negative
   cost basis; a ticker that appears twice.
4. A blank row (all cells empty) is skipped and later rows keep their real line numbers.
5. Header-only file: empty tuple. `MAX_ROWS + 1` rows: refused.
6. Hypothesis (`from hypothesis import given, strategies as st`, `max_examples=300`): for any
   `st.text()`, `parse_holdings_csv(text, HoldingColumns())` returns or raises
   `StatementError`, nothing else.


## Do not
Change other functions, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
