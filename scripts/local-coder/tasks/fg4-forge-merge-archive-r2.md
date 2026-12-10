---
id: fg4-forge-merge-archive-r2
kind: fix
priority: 64
depends_on: [fg3-forge-pulls-r2]
allowed_paths:
  - src/aiplatform/development/forge.py
  - tests/aiplatform/test_forge_merge.py
checks:
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py tests/aiplatform/test_development_guards.py
  - python -m pytest -q tests/aiplatform/test_forge_merge.py
  - ruff check src/aiplatform/development/forge.py tests/aiplatform/test_forge_merge.py
  - ruff format --check src/aiplatform/development/forge.py tests/aiplatform/test_forge_merge.py
  - mypy src/aiplatform/development/forge.py
---
# Mock forge: mirrored merges and archiving

## Goal
Implement `MockForge.mirror_merged` and `MockForge.archive` in `src/aiplatform/development/forge.py` exactly as their docstrings say. They are the last stubs in the file. Tests go in a new file `tests/aiplatform/test_forge_merge.py`. Phase 11, decision 235.

## Read
In `src/aiplatform/development/forge.py`: `MockForge.mirror_merged`, `archive`, and the dataclasses.

## Do
Tests (about 6): after mirror_merged the PR is `merged` and the base branch points at the commit; a second mirror_merged raises; bad commit raises; archive sets `archived`; push after archive raises `ForgeError`; unknown slug raises.

## Edge cases (must be tested)
mirror_merged on a closed PR raises; archive twice is allowed (idempotent).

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
