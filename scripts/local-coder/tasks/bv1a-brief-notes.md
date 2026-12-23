---
id: bv1a-brief-notes
kind: feature
risk: R2
priority: 10
steps: 50
minutes: 35
data_class: public
depends_on: [nl2-recent-op]
allowed_paths:
  - src/aiplatform/aivault/listings.py
  - tests/aiplatform/test_bv1a_brief_notes.py
checks:
  - python -m pytest -q tests/aiplatform/test_bv1a_brief_notes.py tests/aiplatform/test_nl1_recent_notes.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/listings.py tests/aiplatform/test_bv1a_brief_notes.py
  - ruff format --check src/aiplatform/aivault/listings.py tests/aiplatform/test_bv1a_brief_notes.py
  - mypy --follow-imports=silent src/aiplatform/aivault/listings.py
  - pydoclint src/aiplatform/aivault/listings.py
---
# Vault service: the open notes the daily brief needs

## Goal
Write the body of `brief_notes` in src/aiplatform/aivault/listings.py exactly as its docstring says, and create tests/aiplatform/test_bv1a_brief_notes.py. Do not change any docstring, signature or constant that is already there: tests/aiplatform/test_pivot_contracts.py pins them, and you never edit that file. The pin also counts every UPPER_CASE name in the module, so never add an import of one; import the module instead (`from aiplatform.vault import migrate`, then `migrate.FOLDERS`). Remove the `_ = ...` and `_not_written(...)` lines and the trailing `# noqa: DOC502 ...` comment of each function you finish. Now delete `_not_written` and the `NoReturn` import: `recent_notes` is done.

How: one `SELECT rel, type, title, area, status, due, updated FROM notes WHERE ... ORDER BY rel LIMIT ?`. Every value goes in as a `?` parameter. A status that is NULL counts as open, so write `(status IS NULL OR status NOT IN (...))`. Leave out `hidden_areas` in the same way as `recent_notes`, before `LIMIT`. A lead is `type = 'note'` with `substr(rel, 1, 12) = 'notes/leads/'`.

## Tests
Build the index as tests/aiplatform/test_nl1_recent_notes.py does.
- An open task, project and obligation are in, sorted by `rel`; `done`, `dropped` and `someday` ones are out; one without a status is in.
- An asset and a plain note in `captures/` are out. A note in `notes/leads/` is in; a done one is out; one in `notes/leads-old/` is out.
- Each entry has exactly the seven keys; `area` is `""` when missing; `due` and `updated` are the stored texts or None. The note's body text is nowhere in `repr` of the answer.
- A note in a hidden area is out and does not count toward the limit; one without an area is in. A 5,000-character title comes back with 120.
- `BRIEF_MAX` patched to 2 with three notes gives two.

## Read only these
- `cat src/aiplatform/aivault/listings.py`
- `sed -n 14,34p src/aiplatform/vault/index.py`
- `sed -n 1,40p tests/aiplatform/test_nl1_recent_notes.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
