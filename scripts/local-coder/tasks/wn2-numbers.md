---
id: wn2-numbers
kind: feature
risk: R2
priority: 9
steps: 85
minutes: 55
data_class: public
depends_on: [wn1-week-rows]
allowed_paths:
  - scripts/local-coder/weekly_numbers.py
  - tests/aiplatform/test_wn2_numbers.py
checks:
  - python -m pytest -q tests/aiplatform/test_wn2_numbers.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/weekly_numbers.py tests/aiplatform/test_wn2_numbers.py
  - ruff format --check scripts/local-coder/weekly_numbers.py tests/aiplatform/test_wn2_numbers.py
  - mypy --follow-imports=silent scripts/local-coder/weekly_numbers.py
  - pydoclint scripts/local-coder/weekly_numbers.py
---
# Weekly numbers: the figures and the page

## Goal
Write the bodies of `numbers` and `page` in scripts/local-coder/weekly_numbers.py, exactly as their docstrings say. Import `metrics_report` and `tuning` inside `numbers`; add nothing up that they already add up. Give `page` one private helper per section. Delete only each function's `_ = ...` and `_not_written(...)` lines and, where present, the `# noqa: DOC502 ...` comment; keep `_not_written` for the other stubs.

## Tests
Create tests/aiplatform/test_wn2_numbers.py.
Import the module as tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import weekly_numbers`. Use made-up rows with the keys `time`, `result`, `wall_s`, `persona`, and the token keys that `tuning.persona_totals` reads.
- Rows in this week, the week before and older: `totals` and `totals_before` count the right ones; older rows count nowhere.
- `wall` is None without usable times; None, -1, True, NaN and "3" as `wall_s` never raise.
- `occupancy` is None without samples; with a sample per minute for the whole week it says complete.
- `heals` is {"flaky": 1, "healed": 2} for three closed cases of this week and one older.
- `json.dumps(numbers(...), allow_nan=False)` works for empty input and for the full case.
- `page` of empty figures has every section, each with "- No data yet" where nothing is known, and doesn't raise. The full case has "(before: <n>)" in Attempts, whole percents, minutes and not seconds, and "no persona" for an unnamed one. It ends with exactly one newline.

## Read only these
- `sed -n '/^def numbers(/,/^def write(/p' scripts/local-coder/weekly_numbers.py`
- `sed -n 15,36p scripts/local-coder/metrics_report.py`
- `sed -n 111,137p scripts/local-coder/metrics_report.py`
- `sed -n 205,222p scripts/local-coder/metrics_report.py`
- `sed -n 16,33p scripts/local-coder/tuning.py`
- `sed -n 78,100p scripts/local-coder/tuning.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
