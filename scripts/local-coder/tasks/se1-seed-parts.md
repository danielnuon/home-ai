---
id: se1-seed-parts
kind: feature
risk: R2
priority: 5
steps: 70
minutes: 50
data_class: public
allowed_paths:
  - scripts/local-coder/seeded_review.py
  - tests/aiplatform/test_se1_seed_parts.py
checks:
  - python -m pytest -q tests/aiplatform/test_se1_seed_parts.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/seeded_review.py tests/aiplatform/test_se1_seed_parts.py
  - ruff format --check scripts/local-coder/seeded_review.py tests/aiplatform/test_se1_seed_parts.py
  - mypy --follow-imports=silent scripts/local-coder/seeded_review.py
---
# Known bugs: read them and find their lines

## Goal
Write the bodies of `parse_seed`, `load_seeds`, `defect_lines`, `task_id` and `review_text` in scripts/local-coder/seeded_review.py. Delete the `_not_written` call and the `_ = ...` line in each body you write. The docstrings are the full rules; follow them exactly.

There is no git in this sandbox. Edit existing files in place with small replacements; never rewrite a file you have only partly read.

## Read only these
- `sed -n 30,75p scripts/local-coder/seeded_review.py`, then `sed -n '/^def parse_seed/,/^def due/p' scripts/local-coder/seeded_review.py`
- `sed -n '/^class FileDiff/,/^def /p' scripts/local-coder/diffcheck.py`
- `sed -n '/^def review_id/,/^def review_spec/p' scripts/local-coder/review_job.py`
- `cat docs/quality/seeded-defects/december-end/meta.json docs/quality/seeded-defects/december-end/defect.diff`

## Do
1. Import the sibling modules `diffcheck` and `review_job` by name.
2. Put the path rules into one small private helper, so no function grows past the lint limits.
3. `load_seeds` reads files as UTF-8.

## Tests
Create tests/aiplatform/test_se1_seed_parts.py. Load the module as `tests/aiplatform/test_fs1_daily_seeds.py` or a neighbour does: put `scripts/local-coder` on `sys.path`, then `importlib.import_module("seeded_review")`.
- `parse_seed` with a made-up good seed: every field, and `hide` in order without repeats when `also_caught_by` names the test's own file again.
- `parse_seed` refuses, one case each: text that is not JSON; a JSON list; a missing `id`; `id` "Bad"; `path` "a/../b.py", "/a.py", "a//b.py" and "a.txt"; a test file "src/x.py"; `also_caught_by` as a string; a diff of another file; a diff of two files; an empty diff.
- `load_seeds` on the real repository: at least 15 seeds, sorted by id, and every `path` and every file in `hide` exists.
- `load_seeds` on a made-up tree in `tmp_path`: a folder whose `id` differs from its name raises a `ValueError` that starts with the folder's name; a plain file next to the folders is ignored.
- `defect_lines("a\nb\nc\n", "a\nX\nc\n")` is (2,). For "a\nb\nc\n" and "a\nc\n" it is (1, 2). For "a\nb\n" and "b\n" it is (1,). For "a\nb\n" and "a\n" it is (1,). For "a\n" and "a\nb\nc\n" it is (2, 3). Equal texts raise.
- `task_id(date(2026, 1, 2), 1)` is "daily-20260102-1"; 0, 4 and True raise.
- `review_text`: has `id: rv-daily-20260102-1`, the title and the base commit, and holds none of the words "seed", "bug", "planted" or "defect".

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
