---
id: nd4-brief-extras-switch
kind: feature
risk: R2
priority: 8
steps: 60
minutes: 40
data_class: public
gates: [done:nd3-extras-client, done:nd2-extras-op, done:bv5-brief-switch]
allowed_paths:
  - src/aiplatform/personal/brief_job.py
  - tests/aiplatform/test_nd4_extras_switch.py
checks:
  - python -m pytest -q tests/aiplatform/test_nd4_extras_switch.py tests/aiplatform/test_bv5_after_move.py tests/aiplatform/test_bv5_after_week.py tests/aiplatform/test_operations_brief.py tests/aiplatform/test_nd3_vault_extras.py
  - ruff check src/aiplatform/personal/brief_job.py tests/aiplatform/test_nd4_extras_switch.py
  - ruff format --check src/aiplatform/personal/brief_job.py tests/aiplatform/test_nd4_extras_switch.py
  - mypy --follow-imports=silent src/aiplatform/personal/brief_job.py
  - pydoclint src/aiplatform/personal/brief_job.py
---
# Daily brief and weekly review: show the vault's reminders and warranty dates

## Goal
Connect src/aiplatform/personal/vault_extras.py (already in your checkout) in src/aiplatform/personal/brief_job.py. Before the move to the vault nothing changes.

1. `run_daily` and `run_weekly` get a last keyword argument `extras: Callable[[dt.date], vault_extras.Extras | None] = vault_extras.fetch`, described in `Args`.
2. In the branches that run after the move: `run_daily` calls `vault_extras.add_nudges(brief, extras(today), owner)` after `vault_source.add_notes(...)`; `run_weekly` calls `vault_extras.with_renewals(review, extras(today))` after `vault_source.review_from_notes(...)`.

## Tests
Create tests/aiplatform/test_nd4_extras_switch.py.
Import `add_due_case` and `_make_note` from tests/aiplatform/test_bv5_after_move.py and `_setup_db` (it has a warranty) from tests/aiplatform/test_bv5_after_week.py; pass both `vault` and `extras` as fakes.
- No marker: `extras` is never called by either job (pass one that raises `AssertionError`).
- Marker: a nudge is in the written brief once, under "Waiting on you", in the group `Me`; a warranty from the vault is in the weekly review, and the one in the old database's `assets` table is not.
- Marker, `extras` returns None: the brief is written with the line whose ref is `vault-extras`; when `vault` returns None too, only the line with ref `vault` is there. The weekly review keeps the old database's warranty line.
- `extras` is called with the run's own `today`.

## Read only these
- `sed -n '/^def run_daily/,/^def recent/p' src/aiplatform/personal/brief_job.py`
- `sed -n 1,30p src/aiplatform/personal/brief_job.py`
- `grep -n "^def \|^class " -A4 src/aiplatform/personal/vault_extras.py`
- `sed -n 18,105p tests/aiplatform/test_bv5_after_move.py`
- `sed -n 27,75p tests/aiplatform/test_bv5_after_week.py`

## Boundaries
Only the listed paths. Never edit a test_*contracts.py file, or a docstring or constant it pins. No network, no new packages, only made-up values. Never put a note's title, path or text, or a search query, in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
All checks pass.
