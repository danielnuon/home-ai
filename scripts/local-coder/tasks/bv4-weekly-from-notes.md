---
id: bv4-weekly-from-notes
kind: feature
risk: R2
priority: 11
steps: 50
minutes: 35
data_class: public
depends_on: [bv3-brief-add-notes]
allowed_paths:
  - src/aiplatform/personal/vault_source.py
  - tests/aiplatform/test_bv4_weekly_from_notes.py
checks:
  - python -m pytest -q tests/aiplatform/test_bv4_weekly_from_notes.py tests/aiplatform/test_bv2_vault_source.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/personal/vault_source.py tests/aiplatform/test_bv4_weekly_from_notes.py
  - ruff format --check src/aiplatform/personal/vault_source.py tests/aiplatform/test_bv4_weekly_from_notes.py
  - mypy --follow-imports=silent src/aiplatform/personal/vault_source.py
  - pydoclint src/aiplatform/personal/vault_source.py
---
# Weekly review: stale cases and leads from the vault

## Goal
Write the body of `review_from_notes` in src/aiplatform/personal/vault_source.py exactly as its docstring says, and create tests/aiplatform/test_bv4_weekly_from_notes.py. Do not change any docstring, signature or constant that is already there: tests/aiplatform/test_pivot_contracts.py pins them, and you never edit that file. The pin also counts every UPPER_CASE name in the module, so never add an import of one; import the module instead (`from aiplatform.vault import migrate`, then `migrate.FOLDERS`). Remove the `_ = ...` and `_not_written(...)` lines and the trailing `# noqa: DOC502 ...` comment of each function you finish. Now delete `_not_written` and the `NoReturn` import. Use `weekly.STALE_DAYS` through `from aiplatform.personal import weekly`, not an import of the constant.

## Tests
- A task updated exactly `STALE_DAYS` days before `today` is stale; one updated a day later is not; one without `updated` is not.
- A project and an obligation that are old are not stale cases.
- A note in `notes/leads/` is a lead, with `updated` as ISO text; one without `updated` has `when` None and comes first; a note elsewhere is not a lead.
- Renewals, rules, the budget line and the date do not change.
- The old stale cases and leads from `personal.db` are gone from the result, also when `notes` is empty.
- `notes` None: `stale_cases` is `(VAULT_DOWN,)`, `leads` is `()`.

## Read only these
- `sed -n 1,30p src/aiplatform/personal/vault_source.py`
- `grep -n "^def review_from_notes" -A24 src/aiplatform/personal/vault_source.py`
- `sed -n 14,50p src/aiplatform/personal/weekly.py`
- `sed -n 56,80p src/aiplatform/vault/notes.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
