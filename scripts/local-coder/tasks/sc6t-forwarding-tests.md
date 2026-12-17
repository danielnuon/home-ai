---
id: sc6t-forwarding-tests
kind: test
priority: 81
steps: 90
minutes: 40
data_class: public
replaces: [sc6-slop-forwarding]
allowed_paths:
  - tests/aiplatform/test_slop_forwarding.py
checks:
  - python -m pytest -q tests/aiplatform/test_slop_forwarding.py
  - ruff check tests/aiplatform/test_slop_forwarding.py
  - ruff format --check tests/aiplatform/test_slop_forwarding.py
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py
---
# Tests for the slop check's forwarding_wrappers

## Goal
Claude wrote `forwarding_wrappers` in `src/aiplatform/development/slop_check.py` (the slop check is kept
as a queue check by spec v2). Write its tests in a new file `tests/aiplatform/test_slop_forwarding.py`.

## How to work
- Read ONLY the docstring(s): `grep -n "def forwarding_wrappers" src/aiplatform/development/slop_check.py`
  and read 25 lines from each hit with `sed -n`. Also read `sed -n 15,60p` of the same file
  (RULES and constants). Do not read other files.
- Write tests only. Do not change any file under `src/`. If a test you wrote fails
  because the code is wrong, keep the test, mark it `@pytest.mark.xfail(strict=True,
  reason="...")` with the reason in one line, and say so in your final message.
- Every test function has a one-line docstring and `-> None`. Use plain `assert`.
- Tests must check real values (exact results), not just "no exception" or "is a list".
- Run `ruff format` on your test file before finishing.

## Tests
Import from `aiplatform.development.slop_check`.
1. `def a(x, y):\n    return g(x, y)\n` gives one finding: rule "forwarding-wrapper", line 1,
   text "a".
2. A leading docstring is ignored: still flagged.
3. Bare call `def b(x):\n    g(x)\n` is flagged.
4. Methods: `def m(self, x): return self.g(x)` is flagged (self dropped); `cls` likewise.
5. `async def c(x): return await g(x)` is flagged; `async def c(x): return g(x)` is not.
6. Not flagged (parametrize): different order `g(y, x)`; extra literal `g(x, 1)`; keyword
   `g(x=x)`; starred `g(*a)`; `*args` or `**kw` or keyword-only params in the def; a decorator;
   two statements in the body; `return x`.
7. Nested functions at any depth are found; results are in line order.
8. Unparseable source raises ValueError starting "does not parse".
9. Hypothesis `@given(st.text(max_size=200))`: returns a list or raises ValueError only.

