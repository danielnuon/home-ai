---
id: ds1-doc-headings-r2
kind: fix
priority: 55
depends_on: [fm2-frontmatter-problems-r2]
allowed_paths:
  - src/aiplatform/development/docs_checks.py
  - tests/aiplatform/test_docs_headings.py
checks:
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py tests/aiplatform/test_development_guards.py
  - python -m pytest -q tests/aiplatform/test_docs_headings.py
  - ruff check src/aiplatform/development/docs_checks.py tests/aiplatform/test_docs_headings.py
  - ruff format --check src/aiplatform/development/docs_checks.py tests/aiplatform/test_docs_headings.py
  - mypy src/aiplatform/development/docs_checks.py
---
# Find level-2 headings outside code

## Goal
Implement `headings` in `src/aiplatform/development/docs_checks.py` exactly as its docstring says. Tests go in a new file `tests/aiplatform/test_docs_headings.py`. Phase 11, decision 235.

## Read
In `src/aiplatform/development/docs_checks.py`: `headings` only.

## Do
A fence is a line whose stripped text starts with ``` or ~~~; it toggles in-code. Tests (about 6): plain headings in order; `###` and `#` ignored; headings inside a fenced block ignored; text after the heading is stripped; `##NoSpace` is not a heading; an unclosed fence hides everything after it.

## Edge cases (must be tested)
Tilde fences; a heading line with trailing spaces; empty body gives `[]`.

## Rules
- **Write function bodies only.** Do not edit, reformat or remove any docstring, constant, dataclass, import of another module, or function you were not asked to write. `tests/aiplatform/test_phase11_interfaces.py` pins them and fails if you do. An earlier run of this task rewrote the module and was rejected.
- If the stub's docstring seems wrong, stop and say so in your final message instead of changing it.
- Read only what "Read" lists; use `grep -n "def \|^class\|^[A-Z_]* = \|^[A-Z_]*:" <file>` and `sed -n` for ranges. Do not read other modules.
- Implement exactly what the docstring says; do not change any signature, constant or docstring (except deleting the stub lines below).
- In each function you write, delete its `_ = ...` line and its `not_written(...)` call. Other stubs in the file still use `not_written`; keep its import.
- Every test needs a one-line docstring. Write the test file in two or three parts. Finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, keep its Google-style `Raises:` section and remove a `# noqa: DOC502 ...` comment on it if the body now raises directly.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
