---
id: bv3-brief-add-notes
kind: feature
risk: R2
priority: 11
steps: 60
minutes: 40
data_class: public
gates: [done:vb5-closed-status, done:bv2-brief-vault-source]
allowed_paths:
  - src/aiplatform/personal/vault_source.py
  - tests/aiplatform/test_bv3_add_notes.py
checks:
  - python -m pytest -q tests/aiplatform/test_bv3_add_notes.py tests/aiplatform/test_bv2_vault_source.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/personal/vault_source.py tests/aiplatform/test_bv3_add_notes.py
  - ruff format --check src/aiplatform/personal/vault_source.py tests/aiplatform/test_bv3_add_notes.py
  - mypy --follow-imports=silent src/aiplatform/personal/vault_source.py
  - pydoclint src/aiplatform/personal/vault_source.py
---
# Daily brief: add the vault's due items

## Goal
Write the body of `add_notes` in src/aiplatform/personal/vault_source.py exactly as its docstring says, and create tests/aiplatform/test_bv3_add_notes.py. Do not change any docstring, signature or constant that is already there: tests/aiplatform/test_pivot_contracts.py pins them, and you never edit that file. The pin also counts every UPPER_CASE name in the module, so never add an import of one; import the module instead (`from aiplatform.vault import migrate`, then `migrate.FOLDERS`). Remove the `_ = ...` and `_not_written(...)` lines and the trailing `# noqa: DOC502 ...` comment of each function you finish. Leave `_not_written` defined: `review_from_notes` still calls it.

How: use `dataclasses.replace` on the brief and the group; both are frozen. `vault_brief.note_groups(rows, principals, today, away=...)` takes rows of `(principal id, Note, None)` and the mapping `{owner[0]: owner[1]}`; it returns no group when nothing is due. Then change nothing.

## Tests
- Due today: a task gives a `due_cases` line, an obligation due in 3 days an `obligations` line, both in the Owner's group with its agenda kept.
- No group for the Owner yet: a new one comes first, before another principal's group, which is equal to what it was.
- Existing due cases and new ones are sorted by `when`, then title.
- `away=True`: the task is there, the obligation is not.
- Nothing due, and an empty tuple of notes: the result equals the brief.
- `notes` None: `VAULT_DOWN` is the last approval, also when away, and the groups do not change.
- The brief passed in is equal to a copy made before the call.

## Read only these
- `sed -n 1,30p src/aiplatform/personal/vault_source.py`
- `grep -n "^def add_notes" -A24 src/aiplatform/personal/vault_source.py`
- `grep -n "^def note_groups" -A24 src/aiplatform/personal/vault_brief.py`
- `sed -n 27,94p src/aiplatform/personal/brief.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
