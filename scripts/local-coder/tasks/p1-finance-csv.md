---
id: p1-finance-csv
kind: fix
priority: 40
allowed_paths:
  - src/aiplatform/personal/finance_csv.py
  - tests/aiplatform/test_personal_finance_csv.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_finance_csv.py
  - ruff check src/aiplatform/personal/finance_csv.py tests/aiplatform/test_personal_finance_csv.py
  - ruff format --check src/aiplatform/personal/finance_csv.py tests/aiplatform/test_personal_finance_csv.py
  - mypy src/aiplatform/personal/finance_csv.py
---
# Parse CSV bank statements into exact cents

## Goal
`src/aiplatform/personal/finance_csv.py` (spec 20.9, decision 232) has two stubs,
`parse_amount` and `parse_csv`. Implement both exactly as their docstrings say, and test them
in a new file `tests/aiplatform/test_personal_finance_csv.py`.

## How to work
- Read only `finance_csv.py` and, in `src/aiplatform/personal/finance_import.py`, the
  classes `StatementError`, `ParsedRow` and `ParsedStatement` (top 70 lines). Nothing else.
- `parse_amount` must not use float: use a regular expression and `int`, or `decimal.Decimal`.
- Dates: `datetime.strptime(cell.strip(), columns.date_format).date().isoformat()`.
- Use `csv.DictReader(io.StringIO(text))`; `reader.line_num` gives the line number.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, give its docstring a Google-style `Raises:` section.
- Delete the `_ = (...)` line in each function you write. When no stub in the file still calls `_not_written`, delete `_not_written` and the `NoReturn` import too.

## Do
Tests (about 14):
1. `parse_amount` table (parametrize): `"12"`→1200, `"12.5"`→1250, `"12.50"`→1250,
   `"-12.50"`→-1250, `"+3.00"`→300, `"$1,234.56"`→123456, `"-$1,234.5"`→-123450,
   `"(12.00)"`→-1200, `"($7.05)"`→-705, `" 0.01 "`→1, `"0"`→0, `"1,000,000.00"`→100000000.
2. `parse_amount` raises `StatementError` (parametrize): `""`, `"  "`, `"12.345"`, `"abc"`,
   `"-(5.00)"`, `"1.2.3"`, `"$"`, `"12-"`.
3. A signed-amount CSV (header `Date,Description,Amount`, three rows) gives three rows with
   `source_row` 2, 3, 4, ISO dates, stripped payees and cents; balance fields are None.
4. A debit/credit CSV: a debit of `45.10` gives -4510, a credit of `100.00` gives 10000.
5. A blank line in the middle is skipped and the next row keeps its real line number.
6. A zero-amount row is skipped.
7. A missing header raises `StatementError` whose message contains the header name.
8. Bad date, empty payee and bad amount each raise `StatementError` whose message contains
   the line number.
9. A payee with a quoted comma (`"Smith, J"`) is kept whole.
10. Hypothesis (`max_examples=300`): for `st.integers(-10**9, 10**9)` cents, formatting as
    `f"{'-' if c < 0 else ''}{abs(c)//100}.{abs(c)%100:02d}"` and parsing returns `c`;
    also with thousands commas (`f"{abs(c)//100:,}"`).

## Edge cases (spec 8.9.6 rule 2)
- `money-and-numbers` style: no float (test 10 covers values beyond float's exact range),
  negative zero `"-0.00"` gives 0 (add to test 1).
- `text-and-untrusted-input.md`: T1 (whitespace), T2 (a payee with a newline inside a quoted
  field is kept), T6 (a payee with emoji is kept).

## Do not
Change `finance_import.py`, any other file, or any signature.

## Done when
Every command under `checks` passes.
