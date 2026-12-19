---
id: w2-wayfinder-search
kind: feature
priority: 35
steps: 40
minutes: 30
data_class: public
allowed_paths:
  - src/aiplatform/wayfinder.py
  - tests/aiplatform/test_wayfinder_search.py
depends_on:
  - w1-wayfinder-index
checks:
  - python -m pytest -q tests/aiplatform/test_wayfinder_search.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/wayfinder.py tests/aiplatform/test_wayfinder_search.py
  - ruff format --check src/aiplatform/wayfinder.py tests/aiplatform/test_wayfinder_search.py
---
# Wayfinder: write `search` body

## Goal
Write the body of `search` in `src/aiplatform/wayfinder.py` exactly as its docstring says.
Create `tests/aiplatform/test_wayfinder_search.py` with the tests below.

## Read only these
- `sed -n '/^def search(/,/^$/p' src/aiplatform/wayfinder.py` (the function you write).

## Rules
- Do not change any docstring, signature, or constant (pinned by
  `tests/aiplatform/test_factory_contracts.py`; never edit that file). Remove only the `_ = ...` and `_not_written("w2-wayfinder-search")` lines.
- This is the last body in the file: also delete `_not_written` and the `NoReturn` import.
- Standard library only. No network, no new files other than the test file.
- Split *query* into tokens (space-separated, lowercased).
- For each entry, count how many query tokens appear in the entry's `content` (lowercased).
- Sort by score descending; ties broken by original index position.
- Return the top *k* entries (at most the index size).

## Tests to write
1. Index with one entry `{"content": "hello world"}`, query `"hello"`, k=1 returns that entry.
2. Index with two entries: `{"content": "hello world"}` and `{"content": "hello"}`, query `"hello"`, k=2 returns both, in index order (equal scores).
3. Query `"xyz"` with no matches returns `[]`.
4. k=0 returns `[]`.
5. k larger than index size returns all entries.
6. Tie-breaking: two entries with equal score are returned in original index order.

## Done when
Every command under `checks` passes.
