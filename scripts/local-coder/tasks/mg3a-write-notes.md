---
id: mg3a-write-notes
kind: feature
risk: R2
priority: 5
steps: 100
minutes: 60
data_class: public
gates: [done:vm13-readback-results]
allowed_paths:
  - src/aiplatform/vault/migration_write.py
  - tests/aiplatform/test_mg3a_write_notes.py
checks:
  - python -m pytest -q tests/aiplatform/test_mg3a_write_notes.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/migration_write.py tests/aiplatform/test_mg3a_write_notes.py
  - ruff format --check src/aiplatform/vault/migration_write.py tests/aiplatform/test_mg3a_write_notes.py
  - mypy --follow-imports=silent src/aiplatform/vault/migration_write.py
  - pydoclint src/aiplatform/vault/migration_write.py
---
# Migration: write the notes without ever replacing one

## Goal
Write the body of `write_notes` in src/aiplatform/vault/migration_write.py exactly as its docstring says, and create tests/aiplatform/test_mg3a_write_notes.py. Do not change any docstring, signature or constant that is already there: tests/aiplatform/test_pivot_contracts.py pins them, and you never edit that file. The pin also counts every UPPER_CASE name in the module, so never add an import of one; import the module instead (`from aiplatform.vault import migrate`, then `migrate.FOLDERS`). Remove the `_ = ...` and `_not_written(...)` lines and the trailing `# noqa: DOC502 ...` comment of each function you finish. Leave `_not_written` defined: `main` still calls it. This writes private data: an independent reviewer reads every line.

How:
- Work in private helpers of at most 25 lines each: check the batch, look at every path, make the folders, write one note.
- `layout.open_note(root, DataClass.INTERNAL, rel)` returns a file descriptor; read it whole and close it in `finally`. `VaultPathError` becomes `MigrationError(...) from None`. `FileNotFoundError` means missing (also when a folder is missing).
- `migration_check.manifest` takes tuples of `(table, id, rel, anything)`.
- Folders: for `notes/cases`, open `internal/notes` with `layout._walk(root, DataClass.INTERNAL, ("notes",))`, then `os.mkdir("cases", dir_fd=fd)`; `FileExistsError` is fine. Only when this call made the folder, set its mode with `os.chmod("cases", FOLDER_MODE, dir_fd=fd)`. Then open the folder itself with `layout._walk`. An `OSError` with errno `ELOOP` or `ENOTDIR` from `_walk` is a link or a file: raise `MigrationError`.
- A cut-off note from a killed run: the file's bytes are shorter than the wanted ones, `wanted.startswith(found)`, and `os.fstat(fd).st_uid == os.geteuid()`. Remember it in the look, and unlink it by name in its open parent folder just before it is written again.
- A write may be short: loop until every byte is written. On `OSError` while writing, close, `os.unlink(name, dir_fd=parent)` and raise again.
- Every error message is a fixed sentence that names the table at most.

## Tests
Use `tmp_path` with folders `internal/notes` and `internal/projects`, and small helper texts such as `("cases", "c1", "notes/cases/a-c1.md", "# A\n")`. Skip nothing.
1. Two cases and a project are written with those exact bytes; the counts have all five tables.
2. A second call with the same batch succeeds, and the files' `st_mtime_ns` do not change.
3. A path that holds the first 5 bytes, and one that holds none: both are written whole. One with the wanted bytes plus one more is refused.
4. One path already holds other bytes: `MigrationError`, that file is unchanged and no other note was created.
5. Parametrized bad `rel`: `notes/leads/a.md` for a case, `notes/cases/x/a.md`, `notes/cases/../a.md`, `/notes/cases/a.md`, `notes/cases/a.txt`, `notes/cases/.a.md`. Each raises and nothing is written.
6. `internal/notes/cases` is a symlink to another folder: raises, and that folder stays empty.
7. The note's path is a symlink, or a hard link to another file: raises.
8. `internal/notes` is missing: raises.
9. `os.write` patched to write one byte at a time still writes the whole file. `os.fsync` patched to raise `OSError` on the first note leaves no file for that note.
10. The made folder has mode `0o2770` (`stat.S_IMODE`).
11. No error message holds the title, the id or the path.

## Read only these
- `sed -n 1,75p src/aiplatform/vault/migration_write.py`
- `sed -n 50,164p src/aiplatform/vault/layout.py`
- `grep -n "^def manifest" -A20 src/aiplatform/vault/migration_check.py`
- `grep -n "^def check_notes" -A28 src/aiplatform/vault/migration_check.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
