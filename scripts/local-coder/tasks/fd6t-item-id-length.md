---
id: fd6t-item-id-length
kind: tests
risk: R0
priority: 25
steps: 30
minutes: 25
data_class: public
depends_on: [fd4-release-scope]
allowed_paths:
  - tests/aiplatform/test_fd6_item_id_length.py
checks:
  - python -m pytest -q tests/aiplatform/test_fd6_item_id_length.py
  - ruff check tests/aiplatform/test_fd6_item_id_length.py
  - ruff format --check tests/aiplatform/test_fd6_item_id_length.py
---
# Test the shortest and longest item ids a release accepts

## Goal
`_validate_id` in scripts/local-coder/release_scope.py accepts ids of 1 to 64 characters, but no test checks either limit. Create `tests/aiplatform/test_fd6_item_id_length.py`. Change no other file.

## Read only these
- `sed -n 1,45p tests/aiplatform/test_fd4_release_scope.py`

## Do
Call `factory_items([sha], [(sha, item_id, "R0")], set())` with one 40-character sha.
1. Ids `"a"`, `"7"` and `"a" * 64` are accepted, and the one result's `item` equals the id.
2. Ids `""`, `"a" * 65`, `"-a"`, `"A"`, `"a_b"` and the non-string `5` each raise ValueError.

## Done when
Every check passes in /work.
