---
id: cf2-conformance-problems
kind: fix
priority: 59
depends_on: [cf1-conformance-rows]
allowed_paths:
  - src/aiplatform/development/conformance.py
  - tests/aiplatform/test_conformance_problems.py
checks:
  - python -m pytest -q tests/aiplatform/test_conformance_problems.py
  - ruff check src/aiplatform/development/conformance.py tests/aiplatform/test_conformance_problems.py
  - ruff format --check src/aiplatform/development/conformance.py tests/aiplatform/test_conformance_problems.py
  - mypy src/aiplatform/development/conformance.py
---
# Refuse incomplete conformance records

## Goal
Implement `conformance_problems` in `src/aiplatform/development/conformance.py` exactly as its docstring says. Tests go in a new file `tests/aiplatform/test_conformance_problems.py`. Phase 11, decision 235.

## Read
In `src/aiplatform/development/conformance.py`: `STANDARDS`, `VERDICTS`, `Row`, `conformance_problems`.

## Do
Build a full passing record with `[Row(s, "met", "evidence") for s in STANDARDS]`. Tests (about 9): it gives `[]`; dropping one gives `missing: <standard>`; an unknown row; a duplicate; verdict `"done"`; `met` with `""`; `not applicable` with `"  "`; `waived` with `"owner said ok"` (no id) and with `"AP-12ab"` (too short) refused, `"approved in AP-9F3K2Q"` accepted; messages come in the docstring order; standard matched case-insensitively (`"fail closed"`).

## Edge cases (must be tested)
Note of only spaces counts as empty; `AP-` id must be letters or digits (`AP-12-456` is not an id).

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
