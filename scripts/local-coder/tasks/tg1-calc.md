---
id: tg1-calc
kind: feature
risk: R2
priority: 22
steps: 60
minutes: 40
data_class: public
allowed_paths:
  - src/aiplatform/pipeline_engine/calc.py
  - tests/aiplatform/test_tg1_calc.py
checks:
  - python -m pytest -q tests/aiplatform/test_tg1_calc.py
  - ruff check src/aiplatform/pipeline_engine/calc.py tests/aiplatform/test_tg1_calc.py
  - ruff format --check src/aiplatform/pipeline_engine/calc.py tests/aiplatform/test_tg1_calc.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/calc.py
  - pydoclint src/aiplatform/pipeline_engine/calc.py
---
# A calculator that works out one line

## Goal
New file `src/aiplatform/pipeline_engine/calc.py` (spec v2 §22.5). A model writes the line, so treat it as hostile: never `eval`, `exec` or `compile`.
1. `class CalcError(ValueError)`: its text is one of the module's fixed constants and never holds the line.
2. `work_out(line: str) -> str`: `ast.parse(line.strip(), mode="eval")`, then walk the tree. Refuse a line over 200 characters or with a NUL before parsing, and over 60 nodes after. Turn `SyntaxError`, `ValueError`, `RecursionError` and `MemoryError` from the parser into `CalcError`.
   - Numbers: `ast.Constant` of exact type int or float, read as `Decimal(ast.get_source_segment(...))` with `_` removed, so 0.1 + 0.2 is 0.3. Refuse hex, octal and binary, and a literal over 30 characters. Text is allowed only as a date argument.
   - `+ - * / // % **` and unary `+ -`, in a local `decimal` context with precision 28. For `**` the exponent must be whole and from -64 to 64. Any result with `abs(adjusted()) > 30`, and anything not finite, is refused. Catch `decimal.DecimalException`.
   - Functions, called by plain name with positional arguments: `round(x, n=0)` (half up, n from 0 to 10), `abs`, `min`, `max`, `sqrt`, `days("2026-12-31", "2027-04-15")` (second minus first), `add_days("2026-12-31", 90)` (a date) and `weekday("2026-12-31")` ("Thursday", from a fixed tuple).
   - Everything else is refused, also a wrong number of arguments, a wrong kind of argument and a date out of range (`OverflowError`).
   - Result: a number in plain notation without trailing zeros and never "-0"; a date as YYYY-MM-DD.

## Tests (`tests/aiplatform/test_tg1_calc.py`)
- `0.1 + 0.2` is `0.3`; `0.18 * 64.50` is `11.61`; `round(2.675, 2)` is `2.68`; `-7 // 2` and `-7 % 2` as `Decimal` gives them; `1/0`, `9**9**9`, `10**31`, `sqrt(-1)`, `"a" * 9`, `True + 1`, `1e999`, 100 open brackets, `__import__("os")`, `(1).real`, `[1][0]`, `x`, `round(1, n=2)`, `f"{1}"` and an empty line are refused.
- `@given` two dates: `days` equals `(b - a).days` and `add_days(a, days(a, b))` is b.
- `@given` integers up to 10**6: `+ - *` equal Python's own.
- `@given(st.text(max_size=80))`: only a string or `CalcError`, and the error never holds a line of 6 or more characters.

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins. Change an existing file with a short python3 script that replaces the few lines named here, never by writing it again. No network, no new packages, only made-up values.

## Done when
Every check passes. Then submit.
