---
id: lr3b-frontier-id
kind: feature
risk: R1
priority: 4
steps: 40
minutes: 40
data_class: public
depends_on: [lr2b-read-review-faults]
allowed_paths:
  - scripts/local-coder/local_review.py
  - tests/aiplatform/test_lr3_compare.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr3_compare.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/local_review.py tests/aiplatform/test_lr3_compare.py
  - ruff format --check scripts/local-coder/local_review.py tests/aiplatform/test_lr3_compare.py
  - mypy --follow-imports=silent scripts/local-coder/local_review.py
---
# Local reviewer: a frontier line's id must be text

## Goal
In scripts/local-coder/local_review.py:
1. `frontier_records`: the line `{"id": 5, "verdict": "fix"}` is accepted, because the id goes through `str(...)` first. The record is then stored under a number, and sorting it beside text ids fails. Require `isinstance(data.get("id"), str)` before the `re.fullmatch`.
2. `frontier_records`: a line with only spaces or a carriage return is blank. Skip a line when `line.strip()` is empty; it still counts in the line numbers.
3. `rates`: the variable names are swapped (`caught_n` holds the total). Name them `caught`, `defective`, `alarms` and `accepted`. The result does not change.

## Tests
Change only tests/aiplatform/test_lr3_compare.py. Keep every existing case.
- Ids 5, None and `["a"]`, and a line without an id: "line 1: bad id", and no record.
- Lines "   " and "\r" are skipped. Now no test shows that blank lines are counted: replace `test_blank_lines_count_in_line_numbers` with two blank lines, then a bad line, giving exactly `["line 3: not JSON"]`.
- `test_problem_text_never_contains_line_content` never uses its secret, so it can't fail. For each of these lines, holding "made-up-secret", check that there is a problem and that it lacks the secret: text that is not JSON, a JSON list, an unknown key with that name, and that text as `id`, `verdict`, `sha` and `confirmed`. For the id use "Made-up-secret", which is invalid, and compare in lower case.
- Delete the copy of `OUTCOMES` in the test file. Assert that the expected values of the `compare` table are together exactly `set(lr.OUTCOMES)`.

## Read only these
- `sed -n '/^def frontier_records/,/^def compare/p;/^def rates/,/^def report/p' scripts/local-coder/local_review.py`
- `cat tests/aiplatform/test_lr3_compare.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
