---
id: fg2-forge-repos-r2
kind: fix
priority: 62
depends_on: [fg1-slug-r2]
allowed_paths:
  - src/aiplatform/development/forge.py
  - tests/aiplatform/test_forge_repos.py
checks:
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py tests/aiplatform/test_development_guards.py
  - python -m pytest -q tests/aiplatform/test_forge_repos.py
  - ruff check src/aiplatform/development/forge.py tests/aiplatform/test_forge_repos.py
  - ruff format --check src/aiplatform/development/forge.py tests/aiplatform/test_forge_repos.py
  - mypy src/aiplatform/development/forge.py
---
# Mock forge: repositories and pushes

## Goal
Implement `MockForge.create_repo` and `MockForge.push` in `src/aiplatform/development/forge.py` exactly as their docstrings say. Tests go in a new file `tests/aiplatform/test_forge_repos.py`. Phase 11, decision 235.

## Read
In `src/aiplatform/development/forge.py`: `ForgeError`, `valid_slug`, `PullRequest`, `MockRepo`, `MockForge` (up to `open_pull`).

## Do
A commit is valid when it matches `^[0-9a-f]{40}$`. Tests (about 8): create returns a private repo with no branches; duplicate, invalid slug and `private=False` raise `ForgeError`; push sets the branch; a second push moves it; pushing to an unknown repo or with a short commit raises; push updates `head_commit` of an open pull request from that branch (insert one directly into `repo.pulls`) but not of a closed one.

## Edge cases (must be tested)
Push to an archived repo raises (set `archived = True` directly); upper-case hex commit refused.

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
