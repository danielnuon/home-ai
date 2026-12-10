---
id: hd1-holdings-parse
kind: fix
priority: 50
allowed_paths:
  - src/aiplatform/personal/finance_holdings.py
  - tests/aiplatform/test_personal_holdings_parse.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_holdings_parse.py
  - ruff check src/aiplatform/personal/finance_holdings.py tests/aiplatform/test_personal_holdings_parse.py
  - ruff format --check src/aiplatform/personal/finance_holdings.py tests/aiplatform/test_personal_holdings_parse.py
  - mypy src/aiplatform/personal/finance_holdings.py
---
# Holdings import: parsing

## Goal
`src/aiplatform/personal/finance_holdings.py` (decision 236): implement `parse_quantity` and
`parse_holdings_csv` exactly as their docstrings and the dataclass docstrings say. Test them
in a new file `tests/aiplatform/test_personal_holdings_parse.py`. Leave `import_holdings` a stub.

## How to work
- Read only `finance_holdings.py`, plus `grep -n "class StatementError\|^def parse_amount" -A12`
  on `src/aiplatform/personal/finance_import.py` and `src/aiplatform/personal/finance_csv.py`.
- Imports at the top of the module, never inside functions.
- Parse with a regex and integer arithmetic (or `decimal.Decimal` after the regex has
  matched); never `float`.
- Every refusal is a `StatementError` whose message names the line (`f"line {n}: ..."`); no
  other exception may escape `parse_holdings_csv` for any input text.
- Keep `_not_written` and `NoReturn` (`import_holdings` still uses them).
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 12).
1. `parse_quantity`: `"12"` 12000000, `"0.5"` 500000, `" 1,234.000001 "` 1234000001,
   `"0"` 0.
2. Refused: `""`, `"-1"`, `"1.0000001"`, `"1e3"`, `"nan"`, `"inf"`, `"1.2.3"`, `"abc"`, `"."`.
3. A 3-row file in order, with `source_row` 2, 3, 4; tickers upper-cased and stripped
   (`" brk.b "` becomes `"BRK.B"`); cost basis `"$1,234.56"` is 123456; an empty cost-basis
   cell is None.
4. `HoldingColumns(cost_basis=None)`: a file without that column parses, every cost basis None.
5. Refused with the line number: missing Symbol or Quantity header; a row with an extra cell;
   a row with a missing cell; ticker `"BAD TICKER"` (space), `""` or 13 characters; negative
   cost basis; a ticker that appears twice.
6. A blank row (all cells empty) is skipped and later rows keep their real line numbers.
7. Header-only file: empty tuple. `MAX_ROWS + 1` rows: refused.
8. Hypothesis (`from hypothesis import given, strategies as st`, `max_examples=300`): for any
   `st.text()`, `parse_holdings_csv(text, HoldingColumns())` returns or raises
   `StatementError`, nothing else.

## Edge cases (spec 8.9.6 rule 2)
- `parsers.md` style: exponents, NaN, unbalanced rows, duplicate keys, BOM-free text only
  (the caller strips the BOM).

## Do not
Change `import_holdings`, the dataclasses, any other file, or any signature.

## Done when
Every command under `checks` passes.
