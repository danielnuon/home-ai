---
id: sc5t-broad-except-tests
kind: test
priority: 80
steps: 90
minutes: 40
data_class: public
replaces: [sc5-slop-broad-except]
allowed_paths:
  - tests/aiplatform/test_slop_broad_except.py
checks:
  - python -m pytest -q tests/aiplatform/test_slop_broad_except.py
  - ruff check tests/aiplatform/test_slop_broad_except.py
  - ruff format --check tests/aiplatform/test_slop_broad_except.py
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py
---
# Tests for the slop check's broad_excepts

## Goal
Claude wrote `broad_excepts` in `src/aiplatform/development/slop_check.py` (the slop check is kept
as a queue check by spec v2). Write its tests in a new file `tests/aiplatform/test_slop_broad_except.py`.

## How to work
- Read ONLY the docstring(s): `grep -n "def broad_excepts" src/aiplatform/development/slop_check.py`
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
1. `try:\n    x()\nexcept Exception:\n    pass\n` gives one finding: rule "broad-except", line 3,
   text "except Exception:".
2. Bare `except:` with `pass` is flagged; `except ValueError:` is not.
3. `except (ValueError, BaseException):` and `except builtins.Exception:` are flagged.
4. A broad handler whose body has `raise` (bare, or `raise X from e`) is not flagged.
5. A `raise` only inside a nested `def` or `class` in the handler does not count: flagged.
6. Two handlers on lines 3 and 7 come back in line order.
7. `text` is the stripped except line, including a trailing comment if there is one.
8. Parametrize `"def ("`, `"\x00"`, `"(" * 300`: each raises ValueError whose message starts
   "does not parse".
9. `except Exception as e:\n    log(e)` is flagged (logging is not re-raising).
10. Hypothesis `@given(st.text(max_size=200))`: returns a list or raises ValueError only.

