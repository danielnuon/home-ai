---
id: tg1-f1
kind: fix
risk: R2
priority: 22
steps: 50
minutes: 35
data_class: public
depends_on: [tg1-calc]
allowed_paths:
  - src/aiplatform/pipeline_engine/calc.py
  - tests/aiplatform/test_tg1f_calc_faults.py
  - tests/aiplatform/test_tg1_calc.py
checks:
  - python -m pytest -q tests/aiplatform/test_tg1f_calc_faults.py tests/aiplatform/test_tg1_calc.py
  - ruff check src/aiplatform/pipeline_engine/calc.py tests/aiplatform/test_tg1f_calc_faults.py tests/aiplatform/test_tg1_calc.py
  - ruff format --check src/aiplatform/pipeline_engine/calc.py tests/aiplatform/test_tg1f_calc_faults.py tests/aiplatform/test_tg1_calc.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/calc.py
  - pydoclint src/aiplatform/pipeline_engine/calc.py
---
# The calculator: no value without a limit, and powers that work

## Goal
`round(1, 1e9999999)` uses up the memory, `days(...)` gives an int that no limit holds, and `2**3` is refused. In `calc.py`:
1. Every number is a `Decimal`: `_call_days` returns `Decimal((d2 - d1).days)`. In `_eval_node`, pass each Decimal (a constant, a unary or binary result, a call's result) through `_check_result` before returning it.
2. `_eval_unary` and `_eval_binop` refuse an operand that isn't a `Decimal`.
3. `_eval_pow`: the exponent must equal its `to_integral_value()` and be from -64 to 64.
4. A helper `_whole(value) -> int` refuses anything but a whole `Decimal`; use it for `n` in `_call_round` and `_call_add_days`.
5. `work_out` refuses a line that is only text (`tree.body` is a constant string). `_format_result` uses `isoformat()` for a date.
6. Replace the ERR_ constants by three that a model can act on: CANT = "That line can't be worked out.", TOO_BIG = "A number in that line is too large." (in `_check_result`) and BAD_DATE = "Write a date as 2026-12-31, in quotes." (when `fromisoformat` fails).

## Tests
In test_tg1_calc.py, change only the last assertion: the error is one of the three constants. New file test_tg1f_calc_faults.py:
- `2**3` is 8, `2**-2` is 0.25, `1.05**10 * 100` is `162.889462677744140625`; `2**0.5`, `2**65`, `9**9**9` are refused.
- Refused: `round(1, 1e9999999)`, `add_days("2026-12-31", 1e9999999)`, `add_days("2026-12-31", 1.7)`, `round(1.234, 1.5)`, `"abc"`, a date minus a date, `"a" * days("2026-01-01", "2026-01-04")`.
- With `D = days("0001-01-01", "9999-12-31")`: `D**9` is refused.
- `days("2026-12-31", "2027-04-15") / 7` is 15; `round(days("2026-12-31", "2027-04-16") / 7, 1)` is 15.1; `abs(days("2027-04-15", "2026-12-31"))` is 105.
- `add_days("0099-12-31", 1)` is `0100-01-01`.
- Each of the three errors, by its constant.

## Read only these
- `sed -n '/^def _eval_unary/,/^def _format_result/p' src/aiplatform/pipeline_engine/calc.py`
- `sed -n '/^def _eval_node/,$p' src/aiplatform/pipeline_engine/calc.py`

## Boundaries
Only the listed paths. Change a file with a short python3 script that replaces the few lines named here, never by writing it again. Keep every other test. No network, no new packages, only made-up values.

## Done when
Every check passes. Then submit.
