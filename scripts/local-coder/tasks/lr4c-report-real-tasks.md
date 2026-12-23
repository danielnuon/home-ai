---
id: lr4c-report-real-tasks
kind: feature
risk: R1
priority: 4
steps: 40
minutes: 40
data_class: public
depends_on: [lr3b-frontier-id]
allowed_paths:
  - scripts/local-coder/local_review.py
  - tests/aiplatform/test_lr4a_report_text.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr4a_report_text.py tests/aiplatform/test_lr4b_report_main.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/local_review.py tests/aiplatform/test_lr4a_report_text.py
  - ruff format --check scripts/local-coder/local_review.py tests/aiplatform/test_lr4a_report_text.py
  - mypy --follow-imports=silent scripts/local-coder/local_review.py
---
# Local reviewer: the report must work on real task records

## Goal
In scripts/local-coder/local_review.py, `report` breaks two rules of its docstring. Fix the code, not the docstring. If one of these is already right, only add its test.
1. Most task records have no `local_review` key, and `task["local_review"]` then raises `KeyError`. Build `by_id` with `task.get("local_review")`.
2. Each unreadable line becomes its own block, so there is a blank line between the bullets. Make them one block: the bullets joined with one line break, as for the totals.
3. The rows call `compare` a second time and sort again. Build them from `results`, which already has the id and the outcome.

## Tests
Change only tests/aiplatform/test_lr4a_report_text.py. Each new case must fail without its fix.
- `lr.report([*TASKS, {"id": "c"}, {"id": "d", "local_review": None}], FRONTIER, []) == EXPECTED`.
- With `FRONTIER` plus `"c": {"id": "c", "verdict": "fix"}` and a task `{"id": "c"}`: "- no_local: 1" is in the text, and no line starts with "| c |".
- Two problems, "line 3: not JSON" and "line 5: bad id": the text ends with `"\n## Lines that could not be read\n\n- line 3: not JSON\n- line 5: bad id\n"`.
- `test_report_empty` asserts the same thing twice: use `result.count("no data yet") == 2`.
- `lr._share((1, 3)) == "1 of 3 (33%)"` and `lr._share((2, 3)) == "2 of 3 (67%)"`.

## Read only these
- `sed -n '/^def _share/,/^def main/p' scripts/local-coder/local_review.py`
- `cat tests/aiplatform/test_lr4a_report_text.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
