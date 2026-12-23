---
id: mg6-moved-tables-read-only
kind: feature
risk: R2
priority: 7
steps: 60
minutes: 40
data_class: public
gates: [done:mg5-cutover-marker]
allowed_paths:
  - src/aiplatform/tool_server/records_tools.py
  - tests/aiplatform/test_mg6_moved_tables.py
checks:
  - python -m pytest -q tests/aiplatform/test_mg6_moved_tables.py tests/aiplatform/test_tool_server_records.py
  - ruff check src/aiplatform/tool_server/records_tools.py tests/aiplatform/test_mg6_moved_tables.py
  - ruff format --check src/aiplatform/tool_server/records_tools.py tests/aiplatform/test_mg6_moved_tables.py
  - mypy --follow-imports=silent src/aiplatform/tool_server/records_tools.py
  - pydoclint src/aiplatform/tool_server/records_tools.py
---
# Records tool: tables that moved to the vault are read-only

## Goal
After the move, `records.write` must refuse the tables that now live in the vault; otherwise an agent changes a copy nobody reads.

In src/aiplatform/tool_server/records_tools.py:
1. `RecordTools.__init__` gets a last keyword argument `marker: Path | None = None`. Keep it as `self.marker = marker if marker is not None else internal.parent / cutover.MARKER.name` (`from aiplatform.vault import cutover`).
2. In `write`, after the table is known and before any row is read or changed: when `domain` is not restricted (`is_restricted(domain)` is False), `table` is in `cutover.MOVED_TABLES` and `cutover.moved(self.marker)` is True, raise `RecordToolError("<table> moved to the vault; ask for a note instead")` with the table's name.
3. An `OSError` from `cutover.moved` becomes `RecordToolError("can't tell whether this table has moved")`: never write when unsure.
4. Reads, history, the restricted store and every other table do not change. Add one line on this to the module docstring's list, under "Narrow writes".

Create tests/aiplatform/test_mg6_moved_tables.py. Copy the `tools` fixture, `ledger` and `case` from the test file below; make the marker with `(tmp_path / cutover.MARKER.name).write_text("{}")`.
- No marker: an internal case is written as before.
- Marker: an insert and an update by id of a `home` case are refused, and the row and the count do not change. Obligations and assets are refused too.
- Marker: a `finance` case (restricted store) and a `home` contact are still written.
- Marker: `records.read` of an internal case still answers.
- `cutover.moved` patched to raise `PermissionError`: refused, nothing written.

## Read only these
- `sed -n 1,30p src/aiplatform/tool_server/records_tools.py`
- `sed -n 88,106p src/aiplatform/tool_server/records_tools.py`
- `sed -n 204,242p src/aiplatform/tool_server/records_tools.py`
- `sed -n 1,75p tests/aiplatform/test_tool_server_records.py`
- `sed -n 10,45p src/aiplatform/vault/cutover.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
