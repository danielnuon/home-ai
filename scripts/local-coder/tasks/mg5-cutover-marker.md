---
id: mg5-cutover-marker
kind: feature
risk: R2
priority: 5
steps: 60
minutes: 35
data_class: public
allowed_paths:
  - src/aiplatform/vault/cutover.py
  - tests/aiplatform/test_mg5_cutover.py
checks:
  - python -m pytest -q tests/aiplatform/test_mg5_cutover.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/cutover.py tests/aiplatform/test_mg5_cutover.py
  - ruff format --check src/aiplatform/vault/cutover.py tests/aiplatform/test_mg5_cutover.py
  - mypy --follow-imports=silent src/aiplatform/vault/cutover.py
  - pydoclint src/aiplatform/vault/cutover.py
---
# Migration: the marker that switches readers to the vault

## Goal
Write the bodies of `moved` and `write_marker` in src/aiplatform/vault/cutover.py exactly as their docstrings say, and create tests/aiplatform/test_mg5_cutover.py. Do not change any docstring, signature or constant that is already there: tests/aiplatform/test_pivot_contracts.py pins them, and you never edit that file. The pin also counts every UPPER_CASE name in the module, so never add an import of one; import the module instead (`from aiplatform.vault import migrate`, then `migrate.FOLDERS`). Remove the `_ = ...` and `_not_written(...)` lines and the trailing `# noqa: DOC502 ...` comment of each function you finish. Delete `_not_written` and the `NoReturn` import too.

How: check every argument before the file is opened. `bool` is not a count. If writing or `os.fsync` fails, close the descriptor, unlink the file this call made and raise again; never unlink a file that was already there. The umask may cut the mode, so call `os.fchmod(fd, 0o644)`.

## Tests
1. `moved` is False for a missing file and for a missing folder; True for a file, an empty file, a folder and a dangling symlink at that path.
2. `os.lstat` patched to raise `PermissionError`: `moved` raises it.
3. `write_marker` then `json.loads`: exactly the keys `version`, `migrated_at`, `counts`, `total`; the total is the sum; the counts' keys are sorted; the mode is `0o644`; `moved` is now True.
4. Parametrized `ValueError` with no file made: a missing table, an extra table, `-1`, `True`, `1.5`, a time without a zone.
5. A file already there: `FileExistsError`, its bytes are unchanged. A symlink there: `FileExistsError`, its target is not made.
6. `os.fsync` patched to raise `OSError`: it is raised and the file is gone.

## Read only these
- `cat src/aiplatform/vault/cutover.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
