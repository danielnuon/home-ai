---
id: se3-seed-report
kind: feature
risk: R2
priority: 5
steps: 70
minutes: 50
data_class: public
depends_on: [se2-seed-results]
allowed_paths:
  - scripts/local-coder/seeded_review.py
  - tests/aiplatform/test_se3_seed_report.py
checks:
  - python -m pytest -q tests/aiplatform/test_se3_seed_report.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/seeded_review.py tests/aiplatform/test_se3_seed_report.py
  - ruff format --check scripts/local-coder/seeded_review.py tests/aiplatform/test_se3_seed_report.py
  - mypy --follow-imports=silent scripts/local-coder/seeded_review.py
---
# Known bugs: print the report

## Goal
Write the bodies of `report` and `main` in scripts/local-coder/seeded_review.py. Delete the `_not_written` call and the `_ = ...` line in each body you write. The docstrings are the full rules; follow them exactly.

There is no git in this sandbox. Edit existing files in place with small replacements; never rewrite a file you have only partly read.

## Read only these
- `sed -n '/^def parse_results/,/^def build/p' scripts/local-coder/seeded_review.py`
- `grep -n "^SEEDED" scripts/local-coder/merge_policy.py`
- `sed -n '/^def main/,$p' scripts/local-coder/local_review.py` (the same command line)

## Do
1. Take the window and the smallest number from `merge_policy`; do not copy the numbers.
2. The bullets per seed count the same results as the bullets above them.
3. Build each model's section in a private helper.

## Tests
Create tests/aiplatform/test_se3_seed_report.py. Load the module as `tests/aiplatform/test_fs1_daily_seeds.py` or a neighbour does: put `scripts/local-coder` on `sys.path`, then `importlib.import_module("seeded_review")`. Build rows with a small helper.
- Four results of one model, on two days: seed "a" caught, "b" approved, "b" blocked elsewhere (`verdict` "changes", `caught` False), "c" with verdict "none". Compare the whole text with the expected Markdown: "1 of 4 (25%)", one of each kind of miss, "Too few to judge: 10 are needed", and `a: 1 of 1`, `b: 0 of 2`, `c: 0 of 1`.
- Ten results: no "Too few" line.
- 31 results where only the oldest was caught: "0 of 30 (0%)".
- Two models: the one with the newest day comes first; the same newest day sorts by name.
- No results: the heading and "No results yet."
- Problems: their section comes last; without problems it is absent.
- `main(["--root", str(tmp_path)])` prints the report for a file with one good line and one line of bytes that are not UTF-8, returns 0 and writes nothing; a missing file prints "No results yet."

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
