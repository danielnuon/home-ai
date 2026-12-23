---
id: bv5-brief-switch
kind: feature
risk: R2
priority: 11
steps: 60
minutes: 40
data_class: public
gates: [done:bv4-weekly-from-notes, done:mg5-cutover-marker]
allowed_paths:
  - src/aiplatform/personal/brief_job.py
  - tests/aiplatform/test_bv5_brief_switch.py
checks:
  - python -m pytest -q tests/aiplatform/test_bv5_brief_switch.py tests/aiplatform/test_operations_brief.py
  - ruff check src/aiplatform/personal/brief_job.py tests/aiplatform/test_bv5_brief_switch.py
  - ruff format --check src/aiplatform/personal/brief_job.py tests/aiplatform/test_bv5_brief_switch.py
  - mypy --follow-imports=silent src/aiplatform/personal/brief_job.py
  - pydoclint src/aiplatform/personal/brief_job.py
---
# Daily brief and weekly review: read the vault after the move

## Goal
Wire the vault into both jobs in src/aiplatform/personal/brief_job.py. Before the move nothing changes.

1. `run_daily` and `run_weekly` get a last keyword argument `vault: Callable[[], tuple[Note, ...] | None] = vault_source.open_notes`; describe it in `Args`.
2. The move is known from `cutover.moved(db.parent / cutover.MARKER.name)` (`from aiplatform.vault import cutover`). If `moved` raises `OSError`, let it: a failed run shows on the System page, a wrong brief does not.
3. `run_daily` after the move: `slim = vault_source.principals_only(records)`, `brief = collect(slim, inputs)`, then `vault_source.add_notes(brief, vault(), today, owner)`. `owner` is the id and display name of the principal in `slim` whose relationship is `self`. Close both connections in `finally`.
4. `run_weekly` after the move: `collect_weekly(records, today)`, then `vault_source.review_from_notes(review, vault(), today)`.
5. The module docstring: one sentence that cases, obligations and leads come from the vault service once the move's marker exists.

Create tests/aiplatform/test_bv5_brief_switch.py. Make a store as `add_due_case` in tests/aiplatform/test_operations_brief.py does (import it), use `tmp_path / "personal.db"`, and make the marker with `(tmp_path / cutover.MARKER.name).write_text("{}")`.
- No marker: `run_daily` shows the case from the database and never calls `vault` (pass one that raises `AssertionError`). The same for `run_weekly`.
- Marker: the case from the database is not shown, the vault's due task is, once, under `Me`.
- Marker and `vault` returning None: the brief is written, and its approvals hold the line with ref `vault`.
- Marker and no database file: the brief is written with the vault's task, and no database is created.
- Marker: the weekly review's stale cases come from the vault and a renewal still comes from the database.

## Read only these
- `sed -n 1,45p src/aiplatform/personal/brief_job.py`
- `sed -n 103,150p src/aiplatform/personal/brief_job.py`
- `grep -n "^def " -A4 src/aiplatform/personal/vault_source.py`
- `sed -n 1,30p tests/aiplatform/test_operations_brief.py`
- `sed -n 53,84p tests/aiplatform/test_operations_brief.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
