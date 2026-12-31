---
id: mg4b-run-the-move
kind: feature
risk: R2
priority: 6
steps: 70
minutes: 45
data_class: public
depends_on: [mg4a-desk-helpers]
allowed_paths:
  - src/aiplatform/vault/migration_run.py
  - tests/aiplatform/test_mg4b_run_the_move.py
checks:
  - python -m pytest -q tests/aiplatform/test_mg4b_run_the_move.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/migration_run.py tests/aiplatform/test_mg4b_run_the_move.py
  - ruff format --check src/aiplatform/vault/migration_run.py tests/aiplatform/test_mg4b_run_the_move.py
  - mypy --follow-imports=silent src/aiplatform/vault/migration_run.py
  - pydoclint src/aiplatform/vault/migration_run.py
---
# Migration: the dry run and the real run

## Goal
Write the body of `run` in src/aiplatform/vault/migration_run.py exactly as its docstring says, and create tests/aiplatform/test_mg4b_run_the_move.py. Do not change any docstring, signature or constant that is already there: tests/aiplatform/test_pivot_contracts.py pins them, and you never edit that file. The pin also counts every UPPER_CASE name in the module, so never add an import of one; import the module instead (`from aiplatform.vault import cutover`, then `cutover.moved`). Replace the `_ = ...` and `_not_written(...)` lines of `run` and remove its trailing `# noqa: DOC502 ...` comment. Leave `main` and `_not_written` alone: the next task writes `main`.

Write two private helpers first, then `run`:
- `_snapshot(db)`: when `db.is_file()` is false, raise `migrate.MigrationError("There is no personal.db at that path.")`. Otherwise `sqlite3.connect(f"file:{urllib.parse.quote(str(db))}?mode=ro", uri=True)`, return `migration_source.snapshot_notes(conn)`, and close the connection in `finally`.
- `_check_answer(done, counts)`: exit status 0 and stdout that is one JSON object with `ok` true, else `MigrationError("The vault writer failed; nothing was switched over.")`. `counts` that differ: `MigrationError("The vault writer's counts differ; nothing was switched over.")`. Both `from None`. Never add the child's own words.

In `run`, in this order: `cutover.moved(marker)` is `MigrationError("The records were already moved.")`; the snapshot; the summary; return it for a dry run. For apply: `writer_running()` true is `MigrationError("Stop the tool server first; it could change a record during the move.")`; the child; its answer; `writer_running()` again with the same sentence; a second `_snapshot(db)` that differs is `MigrationError("A record changed during the move; nothing was switched over.")`; then the marker, with `datetime.now(UTC)` as its time.

`migration_write` says what the child reads on stdin, and `cutover.write_marker` what it needs.

## Tests
Build the store with `aiplatform.personal.store.migrate` in `tmp_path / "personal.db"` (principal `me`, two cases, one project), a vault in tmp_path with `internal/notes` and `internal/projects`, a `writer_running` that returns False, and a fake `child` that records its call. Its good version loads stdin, calls `migration_write.write_notes` and returns `subprocess.CompletedProcess(argv, 0, stdout, b"")`.
1. Dry run: `applied` False, `total` 3, the child is never called, no marker, the vault is empty, the database file's bytes are the same.
2. Apply: `applied` True, three notes, the marker exists with those counts, argv is `[sys.executable, "-I", "-m", "aiplatform.vault.migration_write"]`.
3. Parametrized failing child: exit 1, empty stdout, not JSON, a JSON list, `ok` false, counts one lower. Each raises `MigrationError`, there is no marker, and a word the child printed is not in the message.
4. After a child that failed once the notes were written, a second apply succeeds.
5. Marker already there: raises for a dry run and for apply; the child is never called.
6. No database: raises, and no file is created there. An empty store: apply gives `total` 0 and a marker.
7. A folder name with a space, `?` and `#` works.
8. `writer_running` True: apply raises before the child runs; a dry run still works. True only on its second call: raises, no marker.
9. A child that also inserts a case through its own connection: raises, no marker.

## Read only these
- `sed -n 18,165p src/aiplatform/vault/migration_run.py`
- `sed -n 25,75p src/aiplatform/vault/cutover.py`
- `sed -n 28,75p src/aiplatform/vault/migration_write.py`
- `sed -n 34,48p src/aiplatform/personal/schema.py`
- `sed -n 14,38p tests/aiplatform/test_mg1_snapshot_notes.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
