---
id: mg1-snapshot-notes
kind: feature
risk: R2
priority: 5
steps: 60
minutes: 40
data_class: public
depends_on: [mg1a-read-rows]
allowed_paths:
  - src/aiplatform/vault/migration_source.py
  - tests/aiplatform/test_mg1_snapshot_notes.py
checks:
  - python -m pytest -q tests/aiplatform/test_mg1_snapshot_notes.py tests/aiplatform/test_mg1a_read_rows.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/migration_source.py tests/aiplatform/test_mg1_snapshot_notes.py
  - ruff format --check src/aiplatform/vault/migration_source.py tests/aiplatform/test_mg1_snapshot_notes.py
  - mypy --follow-imports=silent src/aiplatform/vault/migration_source.py
  - pydoclint src/aiplatform/vault/migration_source.py
---
# Migration: turn the rows into rendered notes

## Goal
Write the body of `snapshot_notes` in src/aiplatform/vault/migration_source.py exactly as its docstring says. The helpers `_details` and `_rows` from the task before are in the file: use them and don't change them. Delete `_not_written`, the `NoReturn` import and the `# noqa: DOC502 ...` comment. Import modules, not names: `from aiplatform.personal import schema` and `from aiplatform.vault import migration_check, notes`.

How:
1. Read the two pragmas. A wrong value raises `migrate.MigrationError` with one fixed sentence.
2. `rows = _rows(conn)`. For each table count its rows from 1. In an `assets` row replace `details_json` by what `_details` returns.
3. `migration_check.prepare_notes(rows)`. When it raises, call `migrate.render(table, row, asset_slugs={})` for each row in order and name the first that raises `KeyError` or `ValueError`. If none does, raise `"the rows can't become notes"`.
4. Each result must pass `notes.parse_note(text, rel=rel, cls=DataClass.INTERNAL)`; a `notes.NoteError` names that row.

A private helper `_refusal(table: str, number: int) -> migrate.MigrationError` builds `f"{table} row {number} in id order can't become a note"`. Raise it `from None`, also for bad details. `migrate.MigrationError` is a `ValueError`.

## Tests
Create tests/aiplatform/test_mg1_snapshot_notes.py. Build the store as tests/aiplatform/test_mg1a_read_rows.py does.
1. One row in each of the five tables gives five entries sorted by table then id, and an obligation that points at the asset has `asset: ` in its text.
2. An asset with details `{"make": "Acme", "year": 2020, "gone": null}` has the lines `- make: Acme` and `- year: 2020`, and no `gone`.
3. The second of two assets by id with the details `[1]`: the message is exactly `assets row 2 in id order can't become a note`.
4. A case in the domain `health` and one in `zq-unknown` raise `cases row 1 in id order can't become a note`.
5. The second of three obligations by id has a `rule` of 600 characters: `obligations row 2 in id order can't become a note`.
6. `PRAGMA application_id = 5` raises and `PRAGMA user_version = 99` raises.
7. An asset with a name of 60 letters and a 32-character hex id, and an obligation that points at it: the obligation's parsed `asset` equals the asset note's file name without `.md`.
8. `conn.total_changes` is the same after a call.

## Read only these
- `cat src/aiplatform/vault/migration_source.py`
- `sed -n 1,45p tests/aiplatform/test_mg1a_read_rows.py`
- `sed -n '/^def prepare_notes/,/^    materialized/p' src/aiplatform/vault/migration_check.py`
- `sed -n 34,92p src/aiplatform/personal/schema.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names that are there stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. Never put a note's title, path, id or text in an error message or a log unless a docstring says so. An independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
