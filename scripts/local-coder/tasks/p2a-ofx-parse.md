---
id: p2a-ofx-parse
kind: fix
priority: 40
allowed_paths:
  - src/aiplatform/personal/finance_ofx.py
  - tests/aiplatform/test_personal_finance_ofx_a.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_finance_ofx_a.py
  - ruff check src/aiplatform/personal/finance_ofx.py tests/aiplatform/test_personal_finance_ofx_a.py
  - ruff format --check src/aiplatform/personal/finance_ofx.py tests/aiplatform/test_personal_finance_ofx_a.py
  - mypy src/aiplatform/personal/finance_ofx.py
---
# Parse OFX and QFX statements without an XML library

## Goal
`src/aiplatform/personal/finance_ofx.py` (spec 20.9, decision 232) has one stub,
`parse_ofx`. Implement it exactly as its docstring says, and test it in a new file
`tests/aiplatform/test_personal_finance_ofx_a.py`.

## How to work
- Read only `finance_ofx.py` and, in `src/aiplatform/personal/finance_import.py`, the
  classes `StatementError`, `ParsedRow` and `ParsedStatement` (top 70 lines). Nothing else.
- Use `re` only. No `xml`, `html` or `lxml` import. Amounts: `decimal.Decimal`, never float;
  check the exponent for more than two places.
- Small private helpers are fine (`_blocks(text, tag)`, `_value(block, tag)`).
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, give its docstring a Google-style `Raises:` section.
- Delete the `_ = (...)` line in each function you write. When no stub in the file still calls `_not_written`, delete `_not_written` and the `NoReturn` import too.


## Context limit
An earlier run of this task ran out of context. Keep reads to what is listed, write the test file in two or three parts, and stop once the checks pass.
- Keep the parser under 90 lines; small helpers are fine.

## Do
Tests (about 7):
1. SGML gives three rows, `source_row` 1-3, dates `YYYY-MM-DD`, exact cents, balance
   123456 on `2026-11-30`.
2. XML gives the same kind of result; a file without `<LEDGERBAL>` has None balances.
3. `NAME` missing → `MEMO` used; both empty → `StatementError`.
4. A zero `TRNAMT` row is skipped and later rows keep their ordinal.
5. Missing `DTPOSTED` or `TRNAMT`, `TRNAMT` `12.345`, and `DTPOSTED` `2026` each raise
   `StatementError` whose message contains the block's ordinal.
6. No `<OFX>` raises `StatementError`.


## Do not
Change `finance_import.py`, any other file, or any signature.

## Done when
Every command under `checks` passes.
