---
id: ds3-adr-numbering-r2
kind: fix
priority: 57
depends_on: [ds2-missing-sections-r2]
allowed_paths:
  - src/aiplatform/development/docs_checks.py
  - tests/aiplatform/test_docs_adr_numbering.py
checks:
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py tests/aiplatform/test_development_guards.py
  - python -m pytest -q tests/aiplatform/test_docs_adr_numbering.py
  - ruff check src/aiplatform/development/docs_checks.py tests/aiplatform/test_docs_adr_numbering.py
  - ruff format --check src/aiplatform/development/docs_checks.py tests/aiplatform/test_docs_adr_numbering.py
  - mypy src/aiplatform/development/docs_checks.py
---
# Check ADR numbering

## Goal
Implement `adr_numbering_problems` in `src/aiplatform/development/docs_checks.py` exactly as its docstring says. It is the last stub in the file. Tests go in a new file `tests/aiplatform/test_docs_adr_numbering.py`. Phase 11, decision 235.

## Read
In `src/aiplatform/development/docs_checks.py`: `ADR_ID`, `adr_numbering_problems`.

## Do
Report in this order: duplicates (sorted), malformed (sorted), missing (ascending). Tests (about 7), plus one Hypothesis test: for any `n` in 1..30 and any shuffle of `ADR-0001..ADR-n`, the result is `[]`; removing any one id `k < n` gives exactly `["missing ADR-%04d" % k]` (`from hypothesis import given, settings, strategies as st`, `max_examples=100`).

## Edge cases (must be tested)
`[]` -> `[]`; `["ADR-0002"]` -> `["missing ADR-0001"]`; `["ADR-0001","ADR-0001"]` -> `["duplicate ADR-0001"]`; `"adr-0001"` and `"ADR-1"` malformed and ignored for numbering.

## Rules
- **Write function bodies only.** Do not edit, reformat or remove any docstring, constant, dataclass, import of another module, or function you were not asked to write. `tests/aiplatform/test_phase11_interfaces.py` pins them and fails if you do. An earlier run of this task rewrote the module and was rejected.
- If the stub's docstring seems wrong, stop and say so in your final message instead of changing it.
- Read only what "Read" lists; use `grep -n "def \|^class\|^[A-Z_]* = \|^[A-Z_]*:" <file>` and `sed -n` for ranges. Do not read other modules.
- Implement exactly what the docstring says; do not change any signature, constant or docstring (except deleting the stub lines below).
- In each function you write, delete its `_ = ...` line and its `not_written(...)` call. This is the last stub in the file: also delete the `from aiplatform.development._stub import not_written` import.
- Every test needs a one-line docstring. Write the test file in two or three parts. Finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, keep its Google-style `Raises:` section and remove a `# noqa: DOC502 ...` comment on it if the body now raises directly.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
