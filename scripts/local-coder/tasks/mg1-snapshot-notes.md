---
id: mg1-snapshot-notes
kind: feature
risk: R2
priority: 5
steps: 95
minutes: 60
data_class: public
gates: [done:mg2-render-keeps-columns, done:vm13-readback-results]
allowed_paths:
  - src/aiplatform/vault/migration_source.py
  - tests/aiplatform/test_mg1_snapshot_notes.py
checks:
  - python -m pytest -q tests/aiplatform/test_mg1_snapshot_notes.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/migration_source.py tests/aiplatform/test_mg1_snapshot_notes.py
  - ruff format --check src/aiplatform/vault/migration_source.py tests/aiplatform/test_mg1_snapshot_notes.py
  - mypy --follow-imports=silent src/aiplatform/vault/migration_source.py
  - pydoclint src/aiplatform/vault/migration_source.py
---
# Migration: read the internal tables as rendered notes

## Goal
Write the body of `snapshot_notes` in src/aiplatform/vault/migration_source.py exactly as its docstring says, and create tests/aiplatform/test_mg1_snapshot_notes.py. Do not change any docstring, signature or constant that is already there: tests/aiplatform/test_pivot_contracts.py pins them, and you never edit that file. The pin also counts every UPPER_CASE name in the module, so never add an import of one; import the module instead (`from aiplatform.vault import migrate`, then `migrate.FOLDERS`). Remove the `_ = ...` and `_not_written(...)` lines and the trailing `# noqa: DOC502 ...` comment of each function you finish. This file has one function, so delete `_not_written` and the `NoReturn` import too. The earlier tasks vm3 to vm13 made src/aiplatform/vault/migration_check.py; it is in your checkout. This reads private data: an independent reviewer reads every line.

How:
- Wrong file, bad details, a refused row and a note that does not read back all raise `migrate.MigrationError`. About one row, the sentence is the docstring's `"<table> row <n> in id order can't become a note"`; anything else is a fixed sentence that names no row. Raise with `from None`, so no value shows in a traceback.
- Parse `details_json` with `json.loads(text, object_pairs_hook=..., parse_constant=...)`. The hook raises on a repeated key; `parse_constant` raises for NaN and Infinity. A nested list or object as a value is refused.
- Table names in the SQL come only from `migrate.FOLDERS`. Column names come from `cursor.description`. Set `row_factory` on a cursor (`cur = conn.cursor(); cur.row_factory = None`), never on `conn`.
- If `conn.in_transaction` is false, run `BEGIN`, and `ROLLBACK` in `finally`.
- A domain that is not a key of `migrate.AREA_FOR_DOMAIN` makes `prepare_notes` raise without saying where. Catch it and call `migrate.render(table, row, asset_slugs={})` for each row in table and id order; name the first that raises. If none does, raise `"the rows can't become notes"`.

## Tests
Build a store with `aiplatform.personal.store.migrate(conn)` on `sqlite3.connect(":memory:")` and insert principals `me` (self) and `p2` (parent) and rows with plain SQL.
1. One row in each of the five tables gives five entries sorted by table then id, each `text` parses with `parse_note`, and an obligation that points at the asset has `asset: ` in its text.
2. An empty store gives `[]`.
3. An asset with details `{"make": "Acme", "year": 2020, "gone": null}` has the lines `- make: Acme` and `- year: 2020`, and no `gone`.
4. Parametrized details that raise `MigrationError`: `not json`, `[1]`, `{"a": 1, "a": 2}`, `{"a": NaN}`, `{"a": {"b": 1}}`.
5. A case in domain `health` and one in domain `zq-unknown` raise, and `str(error)` holds neither the domain, the title nor the id.
6. `PRAGMA application_id = 5` raises; `PRAGMA user_version = 99` raises.
7. Not in a transaction before: `conn.in_transaction` is False after a good call and after a failing one. In a transaction before (`BEGIN`): still True after.
8. `conn.row_factory = sqlite3.Row` before: the result equals the one without it, and `conn.row_factory` is still `sqlite3.Row`.
9. `conn.total_changes` does not change.
10. Real ids: an asset named with 60 letters and a 32-character hex id, and an obligation that points at it. The snapshot succeeds, and the obligation's parsed `asset` equals the asset note's file name without `.md`.
11. The second of three obligations by id has a `rule` of 600 characters: the message is exactly `obligations row 2 in id order can't become a note`.

## Read only these
- `cat src/aiplatform/vault/migration_source.py`
- `sed -n 15,85p src/aiplatform/vault/migrate.py`
- `grep -n "def prepare_notes" -A62 src/aiplatform/vault/migration_check.py`
- `sed -n 34,92p src/aiplatform/personal/schema.py`
- `grep -n "def migrate" -A25 src/aiplatform/personal/store.py`
- `grep -n "def parse_note" -A6 src/aiplatform/vault/notes.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
