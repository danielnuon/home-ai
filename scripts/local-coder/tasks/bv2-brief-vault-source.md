---
id: bv2-brief-vault-source
kind: feature
risk: R2
priority: 10
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/personal/vault_source.py
  - tests/aiplatform/test_bv2_vault_source.py
checks:
  - python -m pytest -q tests/aiplatform/test_bv2_vault_source.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/personal/vault_source.py tests/aiplatform/test_bv2_vault_source.py
  - ruff format --check src/aiplatform/personal/vault_source.py tests/aiplatform/test_bv2_vault_source.py
  - mypy --follow-imports=silent src/aiplatform/personal/vault_source.py
  - pydoclint src/aiplatform/personal/vault_source.py
---
# Daily brief: ask the vault service for its notes

## Goal
Write the bodies of `open_notes` and `principals_only` in src/aiplatform/personal/vault_source.py exactly as their docstrings say, and create tests/aiplatform/test_bv2_vault_source.py. Do not change any docstring, signature or constant that is already there: tests/aiplatform/test_pivot_contracts.py pins them, and you never edit that file. The pin also counts every UPPER_CASE name in the module, so never add an import of one; import the module instead (`from aiplatform.vault import migrate`, then `migrate.FOLDERS`). Remove the `_ = ...` and `_not_written(...)` lines and the trailing `# noqa: DOC502 ...` comment of each function you finish. Leave `_not_written` defined: the other two functions still call it.

How:
- Import `from aiplatform import ipc` and call `ipc.call(socket, {"op": "brief.notes"}, timeout=10.0)`. An answer whose `ok` is not True gives None.
- A private helper `_note(entry: object) -> Note | None` checks one entry: a dict; `rel`, `type` and `title` are non-empty text; `area` is text; `status` is text or None; `due` is None or text for `date.fromisoformat`; `updated` is None or text for `datetime.fromisoformat`; `cls` is `public` or `internal`. One bad entry makes the whole answer None.
- `principals_only`: `sqlite3.connect(":memory:")`, `row_factory = sqlite3.Row`, `store.migrate(conn)`, then insert the copied rows by column name; the SQL column names come from `cursor.description`.

## Tests
Patch `ipc.call` with a function that returns a made-up answer.
- A good answer with one internal task (due, updated, area) and one public project with None values gives two `Note` objects with the right types.
- Parametrized answers that give None: `{"ok": False}`, no `notes`, `notes` not a list, an entry without `rel`, `cls` of `restricted`, `due` of `soon`, `title` of `5`. In each, one good entry is there too.
- `ipc.call` raising `ConnectionRefusedError`, `TimeoutError` and `ValueError` gives None.
- `principals_only`: two principals are copied with every column; cases and obligations in the source are not there; the source is unchanged and still open; a source without a self principal gets `owner` / `Me`; one with a self principal gets no extra row.

## Read only these
- `sed -n 1,85p src/aiplatform/personal/vault_source.py`
- `sed -n 56,80p src/aiplatform/vault/notes.py`
- `sed -n 34,39p src/aiplatform/personal/schema.py`
- `grep -n "def migrate" -A12 src/aiplatform/personal/store.py`
- `grep -n "class Records" -A16 src/aiplatform/personal/store.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
