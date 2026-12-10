---
id: bw1-stage-rail
kind: fix
priority: 70
allowed_paths:
  - src/control_center/backends/engine/work_items.py
  - tests/control_center/test_engine_work_items_rail.py
checks:
  - python -m pytest -q tests/control_center/test_engine_work_items_rail.py
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py
  - ruff check src/control_center/backends/engine/work_items.py tests/control_center/test_engine_work_items_rail.py
  - ruff format --check src/control_center/backends/engine/work_items.py tests/control_center/test_engine_work_items_rail.py
  - mypy src/control_center/backends/engine/work_items.py
---
# Build the Work card stage rail

## Goal
Implement `stage_rail` in `src/control_center/backends/engine/work_items.py` exactly as its docstring says. Tests go in a new file `tests/control_center/test_engine_work_items_rail.py`. Phase 11, decision 236.

## Read
`src/control_center/backends/engine/work_items.py` (about 50 lines). In `src/aiplatform/development/lifecycle.py` only `path`. In `src/control_center/contract/work.py` only the `Stage` class (`grep -n "class Stage" -A6`).

## Do
Tests (about 7): R1 before D0 gives 11 `todo`; R1 at D2 gives `done, done, current` then 8 `todo`, codes D0..D10 in order; R0 at D4 gives `D0 done, D4 current, D5 todo, D6 todo`; R0 done gives 4 `done`; codes match `lifecycle.path`; R3 raises `lifecycle.RiskClassError`.

## Edge cases (must be tested)
A cancelled item at D3 still shows D3 as `current` (only `done` turns everything done).

## Rules
- **Write function bodies only.** Do not edit, reformat or remove any docstring, constant, import of another module, or function you were not asked to write. `tests/aiplatform/test_phase11_interfaces.py` pins them and fails if you do.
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
