---
id: p1b-csv-rows
kind: fix
priority: 40
depends_on: [p1a-csv-amount]
allowed_paths:
  - src/aiplatform/personal/finance_csv.py
  - tests/aiplatform/test_personal_finance_csv_b.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_finance_csv_b.py
  - ruff check src/aiplatform/personal/finance_csv.py tests/aiplatform/test_personal_finance_csv_b.py
  - ruff format --check src/aiplatform/personal/finance_csv.py tests/aiplatform/test_personal_finance_csv_b.py
  - mypy src/aiplatform/personal/finance_csv.py
---
# Parse CSV bank statements into exact cents

## Goal
`src/aiplatform/personal/finance_csv.py` (spec 20.9, decision 232) has two stubs,
`parse_amount` and `parse_csv`. Implement both exactly as their docstrings say, and test them
in a new file `tests/aiplatform/test_personal_finance_csv_b.py`.

## How to work
- Read only `finance_csv.py` and, in `src/aiplatform/personal/finance_import.py`, the
  classes `StatementError`, `ParsedRow` and `ParsedStatement` (top 70 lines). Nothing else.
- `parse_amount` must not use float: use a regular expression and `int`, or `decimal.Decimal`.
- Dates: `datetime.strptime(cell.strip(), columns.date_format).date().isoformat()`.
- Use `csv.DictReader(io.StringIO(text))`; `reader.line_num` gives the line number.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, give its docstring a Google-style `Raises:` section.
- Delete the `_ = (...)` line in each function you write. When no stub in the file still calls `_not_written`, delete `_not_written` and the `NoReturn` import too.


## Context limit
An earlier run of this task ran out of context. Keep reads to what is listed, write the test file in two or three parts, and stop once the checks pass.
- `parse_amount` is already written; implement only `parse_csv`, then delete `_not_written` and the `NoReturn` import. Do not read the p1a test file.

## Do
Tests (about 8):
1. A signed-amount CSV (header `Date,Description,Amount`, three rows) gives three rows with
   `source_row` 2, 3, 4, ISO dates, stripped payees and cents; balance fields are None.
2. A debit/credit CSV: a debit of `45.10` gives -4510, a credit of `100.00` gives 10000.
3. A blank line in the middle is skipped and the next row keeps its real line number.
4. A zero-amount row is skipped.
5. A missing header raises `StatementError` whose message contains the header name.
6. Bad date, empty payee and bad amount each raise `StatementError` whose message contains
   the line number.
7. A payee with a quoted comma (`"Smith, J"`) is kept whole.


## Do not
Change `finance_import.py`, any other file, or any signature.

## Done when
Every command under `checks` passes.
