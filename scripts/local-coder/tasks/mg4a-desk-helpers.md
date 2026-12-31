---
id: mg4a-desk-helpers
kind: feature
risk: R2
priority: 6
steps: 45
minutes: 30
data_class: public
gates: [done:mg1-snapshot-notes]
allowed_paths:
  - src/aiplatform/vault/migration_run.py
  - tests/aiplatform/test_mg4a_desk_helpers.py
checks:
  - python -m pytest -q tests/aiplatform/test_mg4a_desk_helpers.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/migration_run.py tests/aiplatform/test_mg4a_desk_helpers.py
  - ruff format --check src/aiplatform/vault/migration_run.py tests/aiplatform/test_mg4a_desk_helpers.py
  - mypy --follow-imports=silent src/aiplatform/vault/migration_run.py
  - pydoclint src/aiplatform/vault/migration_run.py
---
# Migration: start the writer as the Owner, and see whether the tool server runs

## Goal
Write the bodies of `as_owner` and `tools_running` in src/aiplatform/vault/migration_run.py exactly as their docstrings say, and create tests/aiplatform/test_mg4a_desk_helpers.py. Do not change any docstring, signature or constant that is already there: tests/aiplatform/test_pivot_contracts.py pins them, and you never edit that file. The pin also counts every UPPER_CASE name in the module, so never add an import of one; import the module instead (`from aiplatform.vault import cutover`, then `cutover.moved`). In these two functions replace the `_ = ...` and `_not_written(...)` lines. Leave `run`, `main` and `_not_written` alone: later tasks write them.

- `as_owner`: one `subprocess.run` call. `group` is `pwd.getpwnam(OWNER).pw_gid`.
- `tools_running`: `socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)` in a `with`, `settimeout(2)`, `connect(str(path))`. `FileNotFoundError` and `ConnectionRefusedError` give False, every other `OSError` gives True, and so does a connect that works.

## Tests
1. `as_owner` with `subprocess.run` and `pwd.getpwnam` patched: the positional argument is `argv`, and the keyword arguments are exactly `input` and those in the docstring. `shell` is not among them. It returns what `subprocess.run` returned.
2. `tools_running` is False for a missing path, and for a socket file whose listener was closed.
3. It is True for a listening socket. Bind in a short folder made with `tempfile.mkdtemp()`, because a socket path has a length limit.
4. It is True when `connect` raises `PermissionError`, and when it raises `TimeoutError` (patch `socket.socket` in the module with a small fake).

## Read only these
- `sed -n 18,105p src/aiplatform/vault/migration_run.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
