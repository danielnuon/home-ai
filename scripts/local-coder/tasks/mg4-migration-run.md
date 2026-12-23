---
id: mg4-migration-run
kind: feature
risk: R2
priority: 6
steps: 100
minutes: 60
data_class: public
gates: [done:mg1-snapshot-notes, done:mg2-render-keeps-columns, done:mg3b-write-child, done:mg5-cutover-marker]
allowed_paths:
  - src/aiplatform/vault/migration_run.py
  - tests/aiplatform/test_mg4_migration_run.py
checks:
  - python -m pytest -q tests/aiplatform/test_mg4_migration_run.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/migration_run.py tests/aiplatform/test_mg4_migration_run.py
  - ruff format --check src/aiplatform/vault/migration_run.py tests/aiplatform/test_mg4_migration_run.py
  - mypy --follow-imports=silent src/aiplatform/vault/migration_run.py
  - pydoclint src/aiplatform/vault/migration_run.py
---
# Migration: the desk command, dry run first

## Goal
Write the bodies of `as_owner`, `tools_running`, `run` and `main` in src/aiplatform/vault/migration_run.py exactly as their docstrings say, and create tests/aiplatform/test_mg4_migration_run.py. Do not change any docstring, signature or constant that is already there: tests/aiplatform/test_pivot_contracts.py pins them, and you never edit that file. The pin also counts every UPPER_CASE name in the module, so never add an import of one; import the module instead (`from aiplatform.vault import migrate`, then `migrate.FOLDERS`). Remove the `_ = ...` and `_not_written(...)` lines and the trailing `# noqa: DOC502 ...` comment of each function you finish. Delete `_not_written` and the `NoReturn` import too.

How:
- `as_owner`: the Owner's primary group is `pwd.getpwnam(OWNER).pw_gid`.
- `run`: a missing database is `MigrationError("There is no personal.db at that path.")`, checked with `db.is_file()`. Quote the path with `urllib.parse.quote(str(db))`. Close the connection in `finally`, before the child starts.
- The child's answer: exit status 0 and stdout that is one JSON object. Anything else is `MigrationError("The vault writer failed; nothing was switched over.")`. Counts that differ are `MigrationError("The vault writer's counts differ; nothing was switched over.")`. Never add the child's own words.
- A writer that runs is `MigrationError("Stop the tool server first; it could change a record during the move.")`. A second snapshot that differs is `MigrationError("A record changed during the move; nothing was switched over.")`.
- The marker's time is `datetime.now(UTC)`.
- `main`: `--apply` without root prints `Migration stopped: --apply needs sudo` and returns 1 before anything is opened.

## Tests
Use a store built with `aiplatform.personal.store.migrate` in `tmp_path / "personal.db"` (principal `me`, two cases, one project), a `tmp_path` vault with `internal/notes` and `internal/projects`, a `writer_running` that returns False, and a fake `child` that records its call. Its good version loads stdin, calls `migration_write.write_notes` and returns `subprocess.CompletedProcess(argv, 0, stdout, b"")`.
1. Dry run: `applied` False, `total` 3, the child is never called, no marker, the vault is empty, the database file's bytes are the same.
2. Apply: `applied` True, three notes, the marker exists with those counts, argv is `[sys.executable, "-I", "-m", "aiplatform.vault.migration_write"]`.
3. Parametrized failing child: exit 1, empty stdout, not JSON, `ok` false, counts one lower. Each raises `MigrationError`, there is no marker, and a word the child printed is not in the message.
4. Run again after a child that failed once the notes were written: the second apply succeeds.
5. Marker already there: raises for a dry run and for apply; the child is never called.
6. No database: raises and no file is created there. An empty store: apply gives `total` 0 and a marker.
7. A database path with a space, `?` and `#` in a folder name works.
8. `as_owner` with `subprocess.run` and `pwd.getpwnam` patched: the keyword arguments are exactly those in the docstring, and `shell` is not among them.
9. `writer_running` True: apply raises before the child runs; a dry run still works. True only on its second call: raises, no marker.
10. A child that also inserts a case through its own connection: raises, no marker.
11. `tools_running`: False for a missing path and for a socket file nobody listens on; True for a listening one; True when `connect` raises `PermissionError`.
12. `main`: a dry run prints JSON and returns 0; an `OSError("secret")` from `run` prints `Migration stopped: OSError` and returns 1; `--apply` with `os.geteuid` returning 501 returns 1.

## Read only these
- `cat src/aiplatform/vault/migration_run.py`
- `sed -n 25,75p src/aiplatform/vault/cutover.py`
- `sed -n 28,75p src/aiplatform/vault/migration_write.py`
- `sed -n 34,48p src/aiplatform/personal/schema.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
