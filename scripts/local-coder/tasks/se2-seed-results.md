---
id: se2-seed-results
kind: feature
risk: R2
priority: 5
steps: 70
minutes: 50
data_class: public
depends_on: [se1-seed-parts]
allowed_paths:
  - scripts/local-coder/seeded_review.py
  - tests/aiplatform/test_se2_seed_results.py
checks:
  - python -m pytest -q tests/aiplatform/test_se2_seed_results.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/seeded_review.py tests/aiplatform/test_se2_seed_results.py
  - ruff format --check scripts/local-coder/seeded_review.py tests/aiplatform/test_se2_seed_results.py
  - mypy --follow-imports=silent scripts/local-coder/seeded_review.py
---
# Known bugs: decide what was caught

## Goal
Write the bodies of `due`, `caught`, `result_line`, `parse_results` and `brake_results` in scripts/local-coder/seeded_review.py. Delete the `_not_written` call and the `_ = ...` line in each body you write. The docstrings are the full rules; follow them exactly.

There is no git in this sandbox. Edit existing files in place with small replacements; never rewrite a file you have only partly read.

## Read only these
- `sed -n 30,60p scripts/local-coder/seeded_review.py`, then `sed -n '/^def due/,/^def main/p' scripts/local-coder/seeded_review.py`
- `sed -n '/^def select_seeds/,/^    """$/p;/^def catch_history/,/^    """$/p' scripts/local-coder/seed_schedule.py`
- `sed -n '/^def frontier_records/,/^def compare/p' scripts/local-coder/local_review.py` (the same style of parser)

## Do
1. Import `seed_schedule` by name, and `review_job` if it is not imported yet.
2. Keep one row check per key in a small table or helper, so `parse_results` stays under the lint limits. JSON that nests too deeply raises `RecursionError`: that line is bad too.

## Tests
Create tests/aiplatform/test_se2_seed_results.py. Load the module as `tests/aiplatform/test_fs1_daily_seeds.py` or a neighbour does: put `scripts/local-coder` on `sys.path`, then `importlib.import_module("seeded_review")`.
- `due(["a", "b", "c", "d"], date(2026, 1, 2), [], 3)` is [("daily-20260102-1", "d"), ("daily-20260102-2", "a"), ("daily-20260102-3", "b")]. With room 1, only the first. With "rv-daily-20260102-1" known and room 1, only the second. Room 0 and -1 give []. Two seeds give [].
- `caught`, with the bug at lines (10, 11) of "src/a.py": a blocking finding on line 7 or 14 is True; on line 6 or 15, or in "src/b.py", or `"minor"` on line 10, is False; `blocks` None or False is False even with a blocking finding on line 10; two findings of which only the second is at the bug are True.
- `result_line`: exactly the keys of `RESULT_KEYS` in order, one line, and no text of a finding.
- `parse_results(result_line(...))` gives the row back.
- `parse_results`: later lines win for the same day, seed and model; another model on the same day is its own row; rows come out by day. Bad lines, one each, are reported by number and never quoted: not JSON, a list, a missing key, an extra key, version 2, version true, day "2026-02-30", day "20260102", a blank seed, verdict "maybe", caught 1, sha 5.
- `brake_results`: [] gives []; results of an older model are left out; three results in day order come out in that order.

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
