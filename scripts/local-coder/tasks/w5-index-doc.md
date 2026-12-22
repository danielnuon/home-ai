---
id: w5-index-doc
kind: docs
risk: R0
priority: 30
steps: 20
minutes: 15
data_class: public
gates: [done:w4t-isolated-missing]
allowed_paths:
  - src/aiplatform/wayfinder.py
checks:
  - test "$(grep -c '``title``' src/aiplatform/wayfinder.py)" -eq 1
  - python -m pytest -q tests/aiplatform/test_wayfinder_index.py tests/aiplatform/test_wayfinder_search.py
  - ruff check src/aiplatform/wayfinder.py
  - ruff format --check src/aiplatform/wayfinder.py
---
# Fix the repeated key in build_index's docstring

## Goal
In src/aiplatform/wayfinder.py, the `build_index` docstring lists the keys as "``path``, ``title``, ``title`` (the file name without its extension) and ``content`` ...". Remove the first, bare ``title``, so the sentence reads "keys ``path``, ``title`` (the file name without its extension) and ``content`` (the first 500 characters of the file)". Change nothing else.

## Read only these
- `sed -n 13,26p src/aiplatform/wayfinder.py`

## Done when
Every check above passes in /work. Then submit.
