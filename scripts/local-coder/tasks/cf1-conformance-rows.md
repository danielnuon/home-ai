---
id: cf1-conformance-rows
kind: fix
priority: 58
allowed_paths:
  - src/aiplatform/development/conformance.py
  - tests/aiplatform/test_conformance_rows.py
checks:
  - python -m pytest -q tests/aiplatform/test_conformance_rows.py
  - ruff check src/aiplatform/development/conformance.py tests/aiplatform/test_conformance_rows.py
  - ruff format --check src/aiplatform/development/conformance.py tests/aiplatform/test_conformance_rows.py
  - mypy src/aiplatform/development/conformance.py
---
# Parse the conformance record table

## Goal
Implement `parse_rows` in `src/aiplatform/development/conformance.py` exactly as its docstring says. Tests go in a new file `tests/aiplatform/test_conformance_rows.py`. Phase 11, decision 235.

## Read
`src/aiplatform/development/conformance.py` (about 110 lines).

## Do
A separator row is one whose cells are all made of `-`, `:` and spaces. Cells come from splitting the stripped line on `|` and dropping the first and last empty pieces. Tests (about 7): a 3-row table parses; header and separator skipped; verdict lower-cased; a short row gets `""`; extra cells ignored; text after the table is not parsed; a table whose first header cell is not `Standard` is skipped and the next matching one is used.

## Edge cases (must be tested)
No table -> `[]`; `| Standard |` header with no rows -> `[]`; cell text containing `:` survives.

## Rules
- Read only what "Read" lists; use `grep -n "def \|^class\|^[A-Z_]* = \|^[A-Z_]*:" <file>` and `sed -n` for ranges. Do not read other modules.
- Implement exactly what the docstring says; do not change any signature, constant or docstring (except deleting the stub lines below).
- In each function you write, delete its `_ = ...` line and its `not_written(...)` call. Other stubs in the file still use `not_written`; keep its import.
- Every test needs a one-line docstring. Write the test file in two or three parts. Finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, keep its Google-style `Raises:` section and remove a `# noqa: DOC502 ...` comment on it if the body now raises directly.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
