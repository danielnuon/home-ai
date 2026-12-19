---
id: w1-wayfinder-index
kind: feature
priority: 35
steps: 40
minutes: 30
data_class: public
allowed_paths:
  - src/aiplatform/wayfinder.py
  - tests/aiplatform/test_wayfinder_index.py
checks:
  - python -m pytest -q tests/aiplatform/test_wayfinder_index.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/wayfinder.py tests/aiplatform/test_wayfinder_index.py
  - ruff format --check src/aiplatform/wayfinder.py tests/aiplatform/test_wayfinder_index.py
---
# Wayfinder: write `build_index` body

## Goal
Write the body of `build_index` in `src/aiplatform/wayfinder.py` exactly as its docstring says.
Create `tests/aiplatform/test_wayfinder_index.py` with the tests below.

## Read only these
- `sed -n '/^def build_index(/,/^def search(/p' src/aiplatform/wayfinder.py` (the function you write).

## Rules
- Do not change any docstring, signature, or constant (pinned by
  `tests/aiplatform/test_factory_contracts.py`; never edit that file). Remove only the `_ = ...` and `_not_written("w1-wayfinder-index")` lines.
- Standard library only. No network, no new files other than the test file.
- For each path in *paths*, read the file and create an entry dict with keys `path`, `title`, and `content`.
- `title` is the file's stem (filename without extension).
- `content` is the first 500 characters of the file.
- Files that cannot be read (e.g. `FileNotFoundError`, `PermissionError`) are silently skipped.

## Tests to write
1. A file `/tmp/test_a.txt` containing `"hello world"` produces `{"path": "/tmp/test_a.txt", "title": "test_a", "content": "hello world"}`.
2. A file with 1000 characters produces a `content` of exactly 500 characters.
3. A non-existent path is silently skipped (no entry in the result).
4. An empty list of paths produces `[]`.
5. Two files produce two entries in the same order as the input.

## Done when
Every command under `checks` passes.
