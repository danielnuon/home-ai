---
id: ck1-gate-checklists
kind: fix
priority: 60
depends_on: [cf2-conformance-problems]
allowed_paths:
  - src/aiplatform/development/conformance.py
  - tests/aiplatform/test_gate_checklists.py
checks:
  - python -m pytest -q tests/aiplatform/test_gate_checklists.py
  - ruff check src/aiplatform/development/conformance.py tests/aiplatform/test_gate_checklists.py
  - ruff format --check src/aiplatform/development/conformance.py tests/aiplatform/test_gate_checklists.py
  - mypy src/aiplatform/development/conformance.py
---
# Check the D1 and D2 checklists

## Goal
Implement `checklist_problems` in `src/aiplatform/development/conformance.py` exactly as its docstring says. It is the last stub in the file. Tests go in a new file `tests/aiplatform/test_gate_checklists.py`. Phase 11, decision 235.

## Read
In `src/aiplatform/development/conformance.py`: `D1_LINES`, `D2_LINES`, `checklist_problems`.

## Do
The section runs from its `## ` heading to the next `## ` heading. A checked line matches `^- \[[xX]\] (\d+)\. \S`. Tests (about 9): full D1 list passes for G2; missing line 4 gives `["unchecked: 4"]`; `- [ ] 4.` is unchecked; no section gives `["no D1 checklist"]`; G3 with R1 passes without line 9 and fails without line 10; G3 with R2 needs line 9; heading match is case-insensitive; lines outside the section do not count; gate `"G4"` raises `ValueError`.

## Edge cases (must be tested)
`- [x] 3.` with no text after it does not count; numbers above the limit are ignored; duplicate numbers count once.

## Rules
- Read only what "Read" lists; use `grep -n "def \|^class\|^[A-Z_]* = \|^[A-Z_]*:" <file>` and `sed -n` for ranges. Do not read other modules.
- Implement exactly what the docstring says; do not change any signature, constant or docstring (except deleting the stub lines below).
- In each function you write, delete its `_ = ...` line and its `not_written(...)` call. This is the last stub in the file: also delete the `from aiplatform.development._stub import not_written` import.
- Every test needs a one-line docstring. Write the test file in two or three parts. Finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, keep its Google-style `Raises:` section and remove a `# noqa: DOC502 ...` comment on it if the body now raises directly.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
