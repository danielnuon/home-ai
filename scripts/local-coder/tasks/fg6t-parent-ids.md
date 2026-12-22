---
id: fg6t-parent-ids
kind: tests
risk: R0
priority: 6
steps: 50
minutes: 40
data_class: public
allowed_paths:
  - tests/aiplatform/test_fg6t_parent_ids.py
checks:
  - python -m pytest -q tests/aiplatform/test_fg6t_parent_ids.py
  - ruff check tests/aiplatform/test_fg6t_parent_ids.py
  - ruff format --check tests/aiplatform/test_fg6t_parent_ids.py
---
# Refuse malformed parent ids in the main history

## Goal
Create tests/aiplatform/test_fg6t_parent_ids.py. Review finding: no test covers a malformed parent id in scripts/local-coder/main_watch.py, so changing `or` to `and` in `_validate_digest` goes unnoticed.
Load the module the way tests/aiplatform/test_fg3_green_window.py does. Parametrize over one row (HEAD, parent, "red") with HEAD = "a" * 40 and call `since_last_green(rows, HEAD)`. Each must raise ValueError matching "Bad parent id":
- parent "b" * 39, parent "b" * 41 (hex but wrong length);
- parent "g" * 40, parent "B" * 40 (right length, not lowercase hex).
Then parent "0" * 40 raises ValueError matching "All-zero parent id". A green root row (HEAD, "", "green") returns (). Do not change main_watch.py.

## Read only these
- `sed -n 1,30p tests/aiplatform/test_fg3_green_window.py`
- `sed -n 15,30p scripts/local-coder/main_watch.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit tests/aiplatform/test_factory_contracts.py.

## Done when
All checks pass.
