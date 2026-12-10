---
id: fm2-frontmatter-problems-r2
kind: fix
priority: 54
depends_on: [fm1-frontmatter-split-r2]
allowed_paths:
  - src/aiplatform/development/docs_checks.py
  - tests/aiplatform/test_docs_frontmatter_problems.py
checks:
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py tests/aiplatform/test_development_guards.py
  - python -m pytest -q tests/aiplatform/test_docs_frontmatter_problems.py
  - ruff check src/aiplatform/development/docs_checks.py tests/aiplatform/test_docs_frontmatter_problems.py
  - ruff format --check src/aiplatform/development/docs_checks.py tests/aiplatform/test_docs_frontmatter_problems.py
  - mypy src/aiplatform/development/docs_checks.py
---
# Report frontmatter problems

## Goal
Implement `frontmatter_problems` in `src/aiplatform/development/docs_checks.py` exactly as its docstring says. Tests go in a new file `tests/aiplatform/test_docs_frontmatter_problems.py`. Phase 11, decision 235.

## Read
`src/aiplatform/development/docs_checks.py` lines 1-100 only.

## Do
Start each test from this valid dict (verbatim) and change one thing:

```python
GOOD = {
    "id": "ADR-0007",
    "title": "T",
    "type": "adr",
    "status": "accepted",
    "owner_role": "ARC-1",
    "approver": "owner",
    "created": "2026-10-24",
    "last_reviewed": "2026-10-24",
    "review_cadence_days": "180",
    "data_class": "internal",
    "covers": ["src/**"],
    "supersedes": [],
}
```
Tests (about 10): GOOD gives `[]`; each missing required key gives `"<path>: missing <key>"`; bad type, bad status, bad date `2026-1-4`, cadence `"0"`, `"-3"`, `"x"`, bad data class, ADR id `ADR-7`, `covers: "src"` (not a list), `title: ["a"]` (a list) each give one message; several problems come in the docstring's order; a prd with id `PRD-1` is fine (only ADRs check the id).

## Edge cases (must be tested)
Cadence `"007"` is a positive integer (7); `created` `"2026-02-30"` matches `DATE` (format only, no calendar check); missing `type` is reported once and the ADR id is not checked.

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
