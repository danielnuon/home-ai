---
id: mg1a-read-rows
kind: feature
risk: R2
priority: 5
steps: 60
minutes: 40
data_class: public
gates: [done:mg2-render-keeps-columns, done:vm13-readback-results]
allowed_paths:
  - src/aiplatform/vault/migration_source.py
  - tests/aiplatform/test_mg1a_read_rows.py
checks:
  - python -m pytest -q tests/aiplatform/test_mg1a_read_rows.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/vault/migration_source.py tests/aiplatform/test_mg1a_read_rows.py
  - ruff format --check src/aiplatform/vault/migration_source.py tests/aiplatform/test_mg1a_read_rows.py
  - mypy --follow-imports=silent src/aiplatform/vault/migration_source.py
  - pydoclint src/aiplatform/vault/migration_source.py
---
# Migration: read the rows of the internal tables

## Goal
In src/aiplatform/vault/migration_source.py add two private helpers above `snapshot_notes`, each with a full docstring (Args, Returns, Raises). Do not touch `snapshot_notes` or `_not_written`: the next task, mg1, uses the helpers there. Import `json` and `from aiplatform.vault import migrate`.

1. `_details(text: str) -> dict[str, object]`: an asset's details. `json.loads(text, object_pairs_hook=..., parse_constant=...)`. It must be an object with no repeated key and no NaN or Infinity, and every value must be text, a number, true, false or null. Null values are left out of the result. Anything else, also a `RecursionError`, raises `migrate.MigrationError("bad details")` `from None`.
2. `_rows(conn: sqlite3.Connection) -> list[tuple[str, dict[str, object]]]`: every row of the tables in `migrate.FOLDERS`, table names sorted, rows by `id`, each as `(table, row)` with the row a plain dict by column name. Values stay as they are; `details_json` is not parsed here.
   - Use one cursor with `cur = conn.cursor(); cur.row_factory = None`, and the names in `cur.description`. Never set `conn.row_factory`.
   - If `conn.in_transaction` is False, run `BEGIN` first and `ROLLBACK` in `finally`. If it is True, leave the transaction open.

## Tests
Create tests/aiplatform/test_mg1a_read_rows.py. Load the module with `from aiplatform.vault import migration_source`. Build a store with `aiplatform.personal.store.migrate(conn)` on `sqlite3.connect(":memory:", isolation_level=None)`, insert the principal `me` (relationship `self`) and rows with plain SQL.
- `_details`: `{"make": "Acme", "year": 2020, "gone": null}` gives `make` and `year` only. Parametrized refusals: `not json`, `[1]`, `{"a": 1, "a": 2}`, `{"a": NaN}`, `{"a": {"b": 1}}`, `{"a": [1]}`. Each has the message `bad details` and `__cause__` None.
- `_rows`: two assets and two cases inserted in the wrong order come back by table, then id. An empty store gives `[]`.
- Before the call no transaction: `conn.in_transaction` is False after it. After `conn.execute("BEGIN")`: still True after it.
- With a dropped table (`DROP TABLE leads`) the call raises `sqlite3.OperationalError` and `conn.in_transaction` is False.
- With `conn.row_factory = sqlite3.Row` the result is the same and `conn.row_factory` is still `sqlite3.Row`.

## Read only these
- `sed -n 1,25p src/aiplatform/vault/migration_source.py`
- `sed -n '/^FOLDERS/,/^}/p' src/aiplatform/vault/migrate.py`
- `sed -n 34,92p src/aiplatform/personal/schema.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names that are there stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. Never put a note's title, path, id or text in an error message or a log unless a docstring says so. An independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
