---
id: fg3-forge-pulls-r2
kind: fix
priority: 63
depends_on: [fg2-forge-repos-r2]
allowed_paths:
  - src/aiplatform/development/forge.py
  - tests/aiplatform/test_forge_pulls.py
checks:
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py tests/aiplatform/test_development_guards.py
  - python -m pytest -q tests/aiplatform/test_forge_pulls.py
  - ruff check src/aiplatform/development/forge.py tests/aiplatform/test_forge_pulls.py
  - ruff format --check src/aiplatform/development/forge.py tests/aiplatform/test_forge_pulls.py
  - mypy src/aiplatform/development/forge.py
---
# Mock forge: pull requests and statuses

## Goal
Implement `MockForge.open_pull` and `MockForge.set_status` in `src/aiplatform/development/forge.py` exactly as their docstrings say. Tests go in a new file `tests/aiplatform/test_forge_pulls.py`. Phase 11, decision 235.

## Read
In `src/aiplatform/development/forge.py`: `STATUS_STATES`, `PullRequest`, `MockRepo`, `MockForge.open_pull`, `set_status`, and `create_repo`/`push` signatures.

## Do
Tests (about 8): numbers 1, 2 per repo and restart at 1 in another repo; `head_commit` is the head branch's commit; missing branch, `head == base`, duplicate open PR from the same head raise; after the first PR is set to `state = "closed"` directly, a new one from the same head is allowed; set_status records `statuses[context] = state`; bad state, unknown number, closed PR raise.

## Edge cases (must be tested)
Status overwrite for the same context keeps the latest; title may be empty.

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
