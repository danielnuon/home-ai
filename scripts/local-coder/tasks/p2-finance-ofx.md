---
id: p2-finance-ofx
kind: fix
priority: 40
allowed_paths:
  - src/aiplatform/personal/finance_ofx.py
  - tests/aiplatform/test_personal_finance_ofx.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_finance_ofx.py
  - ruff check src/aiplatform/personal/finance_ofx.py tests/aiplatform/test_personal_finance_ofx.py
  - ruff format --check src/aiplatform/personal/finance_ofx.py tests/aiplatform/test_personal_finance_ofx.py
  - mypy src/aiplatform/personal/finance_ofx.py
---
# Parse OFX and QFX statements without an XML library

## Goal
`src/aiplatform/personal/finance_ofx.py` (spec 20.9, decision 232) has one stub,
`parse_ofx`. Implement it exactly as its docstring says, and test it in a new file
`tests/aiplatform/test_personal_finance_ofx.py`.

## How to work
- Read only `finance_ofx.py` and, in `src/aiplatform/personal/finance_import.py`, the
  classes `StatementError`, `ParsedRow` and `ParsedStatement` (top 70 lines). Nothing else.
- Use `re` only. No `xml`, `html` or `lxml` import. Amounts: `decimal.Decimal`, never float;
  check the exponent for more than two places.
- Small private helpers are fine (`_blocks(text, tag)`, `_value(block, tag)`).
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, give its docstring a Google-style `Raises:` section.
- Delete the `_ = (...)` line in each function you write. When no stub in the file still calls `_not_written`, delete `_not_written` and the `NoReturn` import too.

## Do
Tests (about 12). Write two fixtures as module constants: `SGML` (OFXHEADER:100 lines,
then `<OFX>` with no closing tags on leaf elements, three `<STMTTRN>` blocks, `<LEDGERBAL>`
with `<BALAMT>1234.56` and `<DTASOF>20261130120000[-5:EST]`) and `XML` (`<?xml ...?>`
header, every leaf closed, two blocks).
1. SGML gives three rows, `source_row` 1-3, dates `YYYY-MM-DD`, exact cents, balance
   123456 on `2026-11-30`.
2. XML gives the same kind of result; a file without `<LEDGERBAL>` has None balances.
3. Lower-case tags parse the same.
4. `NAME` missing → `MEMO` used; both empty → `StatementError`.
5. `&amp;` in a payee becomes `&`; `&#65;` and `&foo;` are left as is.
6. A zero `TRNAMT` row is skipped and later rows keep their ordinal.
7. Missing `DTPOSTED` or `TRNAMT`, `TRNAMT` `12.345`, and `DTPOSTED` `2026` each raise
   `StatementError` whose message contains the block's ordinal.
8. No `<OFX>` raises `StatementError`.
9. A QFX header (`<?OFX OFXHEADER="200" ...?>` plus `INTU.BID` lines) parses.
10. A hostile file with `<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>` before
    `<OFX>` and `&e;` as a payee parses with payee `&e;` (no entity expansion).
11. Hypothesis (`max_examples=200`): for integer cents `c` (`-10**9..10**9`, not 0), a
    one-block file with `TRNAMT` formatted from `c` parses to `c`.

## Edge cases (spec 8.9.6 rule 2)
- `text-and-untrusted-input.md`: T1, T6 (emoji payee), T8 (test 10: hostile input).
- Windows line endings (`\r\n`) parse the same (add to test 1).

## Do not
Change `finance_import.py`, any other file, or any signature.

## Done when
Every command under `checks` passes.
