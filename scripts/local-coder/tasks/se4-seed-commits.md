---
id: se4-seed-commits
kind: feature
risk: R2
priority: 5
steps: 50
minutes: 35
data_class: public
depends_on: [se3-seed-report]
allowed_paths:
  - scripts/local-coder/seeded_review.py
  - tests/aiplatform/test_se4_seed_commits.py
checks:
  - python -m pytest -q tests/aiplatform/test_se4_seed_commits.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/seeded_review.py tests/aiplatform/test_se4_seed_commits.py
  - ruff format --check scripts/local-coder/seeded_review.py tests/aiplatform/test_se4_seed_commits.py
  - mypy --follow-imports=silent scripts/local-coder/seeded_review.py
---
# Known bugs: build the change to review

## Goal
Write the body of `build` in scripts/local-coder/seeded_review.py, the last one, and delete `_not_written` with the imports only it used. Delete the `_not_written` call and the `_ = ...` line in each body you write. The docstrings are the full rules; follow them exactly.

There is no git in this sandbox. Edit existing files in place with small replacements; never rewrite a file you have only partly read.

## Read only these
- `sed -n '/^class Seed/,/^def parse_seed/p;/^def defect_lines/,/^def task_id/p;/^def build/,$p' scripts/local-coder/seeded_review.py`

## Do
Make exactly the ten calls in the docstring, in that order. Strip the ids that `write-tree` and `commit-tree` print; never strip the two file texts.

## Tests
Create tests/aiplatform/test_se4_seed_commits.py. Load the module as `tests/aiplatform/test_fs1_daily_seeds.py` or a neighbour does: put `scripts/local-coder` on `sys.path`, then `importlib.import_module("seeded_review")`. The sandbox has no git, so use a fake `git(*args, stdin="")` that records each call and returns a canned answer per call.
- The ten calls, compared as one list with their arguments and `stdin`, for a seed with two files in `hide`.
- The answer's `base`, `head` and `lines`, when the canned ids end with a line break.
- The same good and bad text: `ValueError`, and no `commit-tree` call.
- `apply` raising `subprocess.CalledProcessError`: it is raised on, and nothing is called after it.

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
