---
id: p2b-ofx-tests
kind: fix
priority: 40
depends_on: [p2a-ofx-parse]
allowed_paths:
  - src/aiplatform/personal/finance_ofx.py
  - tests/aiplatform/test_personal_finance_ofx_b.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_finance_ofx_b.py
  - ruff check src/aiplatform/personal/finance_ofx.py tests/aiplatform/test_personal_finance_ofx_b.py
  - ruff format --check src/aiplatform/personal/finance_ofx.py tests/aiplatform/test_personal_finance_ofx_b.py
  - mypy src/aiplatform/personal/finance_ofx.py
---
# Parse OFX and QFX statements without an XML library

## Goal
The function under test is already written by the task this one depends on. Add the tests below in the new test file named under `checks`.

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
- `parse_ofx` is already written; fix it only if a test here shows it breaks its docstring. Do not read the p2a test file.

## Do
Tests (about 6):
1. Lower-case tags parse the same.
2. `&amp;` in a payee becomes `&`; `&#65;` and `&foo;` are left as is.
3. A QFX header (`<?OFX OFXHEADER="200" ...?>` plus `INTU.BID` lines) parses.
4. A hostile file with `<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>` before
    `<OFX>` and `&e;` as a payee parses with payee `&e;` (no entity expansion).
5. Hypothesis (`max_examples=200`): for integer cents `c` (`-10**9..10**9`, not 0), a
    one-block file with `TRNAMT` formatted from `c` parses to `c`.


## Edge cases (spec 8.9.6 rule 2)
- `text-and-untrusted-input.md`: T1, T6 (emoji payee), T8 (test 10: hostile input).
- Windows line endings (`\r\n`) parse the same (add to test 1).

## Do not
Change `finance_import.py`, any other file, or any signature.

## Done when
Every command under `checks` passes.
