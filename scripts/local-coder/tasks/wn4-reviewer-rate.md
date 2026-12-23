---
id: wn4-reviewer-rate
kind: feature
risk: R2
priority: 9
steps: 60
minutes: 40
data_class: public
depends_on: [wn3-write-week]
gates: ["done:se2-seed-results"]
allowed_paths:
  - scripts/local-coder/reviewer_rate.py
  - scripts/local-coder/weekly_numbers.py
  - tests/aiplatform/test_wn4_reviewer_rate.py
checks:
  - python -m pytest -q tests/aiplatform/test_wn4_reviewer_rate.py tests/aiplatform/test_wn3_write_week.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/reviewer_rate.py scripts/local-coder/weekly_numbers.py tests/aiplatform/test_wn4_reviewer_rate.py
  - ruff format --check scripts/local-coder/reviewer_rate.py scripts/local-coder/weekly_numbers.py tests/aiplatform/test_wn4_reviewer_rate.py
  - mypy --follow-imports=silent scripts/local-coder/reviewer_rate.py scripts/local-coder/weekly_numbers.py
  - pydoclint scripts/local-coder/reviewer_rate.py scripts/local-coder/weekly_numbers.py
---
# Weekly numbers: how many known bugs the local reviewer caught

## Goal
1. Create scripts/local-coder/reviewer_rate.py, two pure functions with docstrings:
   - `figures(text: str, end: datetime.date) -> dict[str, Any] | None`. `rows, problems = seeded_review.parse_results(text)`; keep the rows whose `day` is before `end`. None when no row is left and `problems` is empty. Otherwise `model` (the last kept row's, or None), `caught` (how many True) and `tried` (how many) over the last `merge_policy.SEEDED_WINDOW` values of `seeded_review.brake_results(kept rows)`, `enough` (`tried >= merge_policy.SEEDED_MIN_SAMPLES`) and `unreadable` (`len(problems)`).
   - `section(found: Mapping[str, Any] | None) -> str`. The heading `## Local reviewer`, a blank line, then `- No data yet` for None or `tried` 0, else `- Known bugs caught: <caught> of <tried> (<whole percent>%)`, and `- Too few to judge yet` when `enough` is False. With `unreadable` above 0 a last line `- Unreadable results: <n>`. It ends with one newline. The model's name stays in the JSON and out of the page.
2. In `write` of scripts/local-coder/weekly_numbers.py: read `root / seeded_review.RESULTS_FILE` as UTF-8 with `errors="replace"`, "" when it is missing. Put `reviewer_rate.figures(text, <the week's end as a date>)` into the JSON under `reviewer`, and add a blank line and `reviewer_rate.section(...)` of it to the end of the page. Don't change its docstring, `numbers` or `page`.

## Tests
Create tests/aiplatform/test_wn4_reviewer_rate.py.
Import the modules as tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines. Make result lines with `json.dumps` of all of `seeded_review.RESULT_KEYS`.
- Text "": None, and the section says "No data yet".
- 40 results of one model, the first 10 caught and the last 30 not: 0 of 30. Reversed: 30 of 30 and 100%.
- Model "a" caught 5, then model "b" missed 2: `model` "b", 0 of 2, `enough` False, and the page says too few.
- A result on the day `end` is left out, one a day earlier counts.
- One broken line beside a good one: `unreadable` 1. Only broken lines: `tried` 0, "No data yet" and the unreadable line.
- 2 caught of 3: "67%".
- `weekly_numbers.write` with a results file: the JSON has `reviewer` and the page ends with the section, after a blank line. Without the file: `reviewer` is null and the page still ends with the section.

## Read only these
- `sed -n '/^SEEDS_DIR/,/^TASK_PREFIX/p;/^def parse_results(/,/^def report(/p' scripts/local-coder/seeded_review.py`
- `sed -n '/^SEEDED_/,/^"""/p' scripts/local-coder/merge_policy.py`
- `sed -n '/^import /p;/^from /p;/^def write(/,$p' scripts/local-coder/weekly_numbers.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
