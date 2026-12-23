---
id: mg3b-write-child
kind: feature
risk: R2
priority: 5
steps: 70
minutes: 45
data_class: public
depends_on: [mg3a-write-notes]
allowed_paths:
  - src/aiplatform/vault/migration_write.py
  - tests/aiplatform/test_mg3b_write_child.py
checks:
  - python -m pytest -q tests/aiplatform/test_mg3b_write_child.py tests/aiplatform/test_mg3a_write_notes.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/migration_write.py tests/aiplatform/test_mg3b_write_child.py
  - ruff format --check src/aiplatform/vault/migration_write.py tests/aiplatform/test_mg3b_write_child.py
  - mypy --follow-imports=silent src/aiplatform/vault/migration_write.py
  - pydoclint src/aiplatform/vault/migration_write.py
---
# Migration: the child process that writes as the Owner

## Goal
Write the body of `main` in src/aiplatform/vault/migration_write.py exactly as its docstring says, and create tests/aiplatform/test_mg3b_write_child.py. Do not change any docstring, signature or constant that is already there: tests/aiplatform/test_pivot_contracts.py pins them, and you never edit that file. The pin also counts every UPPER_CASE name in the module, so never add an import of one; import the module instead (`from aiplatform.vault import migrate`, then `migrate.FOLDERS`). Remove the `_ = ...` and `_not_written(...)` lines and the trailing `# noqa: DOC502 ...` comment of each function you finish. Now delete `_not_written` and the `NoReturn` import. `write_notes` in the same file is done; do not change it.

How: read `MAX_INPUT_BYTES + 1` bytes and refuse when that many came. The object has exactly the keys `root` and `notes`; `root` is an absolute path as text; every note is a list of exactly four texts and becomes a tuple. A private helper `_request(data: bytes) -> tuple[Path, list[Entry]] | None` does the checks and returns None for bad input (also bad UTF-8 or JSON, and `RecursionError`).

## Tests
Call `main(io.BytesIO(...), io.StringIO())` with `os.geteuid` patched to return 501, on a `tmp_path` vault with `internal/notes` and `internal/projects`.
1. A good batch returns 0 and prints one line that is `{"ok": true, "counts": {...}}`; the note exists.
2. `os.geteuid` returning 0: returns 1, the message is "Refusing to run as root.", and stdin was not read.
3. Parametrized bad input gives "Bad input." and 1: empty, not JSON, a list, a missing key, an extra key, a relative root, a note with three items, a note with a number in it, bytes that are not UTF-8.
4. `MAX_INPUT_BYTES` patched to 10 with 11 bytes gives "Bad input.".
5. A different note already there gives the vault sentence and 1.
6. `write_notes` patched to raise `OSError("secret /path")`: "The disk refused a write.", and the output does not hold `secret`.
7. `write_notes` patched to raise `RuntimeError`: it propagates.

## Read only these
- `cat src/aiplatform/vault/migration_write.py`
- `sed -n 1,40p tests/aiplatform/test_mg3a_write_notes.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
