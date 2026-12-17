---
id: vm2-render
kind: feature
priority: 43
steps: 110
minutes: 45
data_class: public
depends_on: [vm1-front-matter-writer, vn3r-parse-note]
allowed_paths:
  - src/aiplatform/vault/migrate.py
  - tests/aiplatform/test_vault_migrate_render.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_migrate_render.py tests/aiplatform/test_vault_interfaces.py
  - python -m pytest -q tests/aiplatform/test_vault_migrate_writer.py
  - ruff check src/aiplatform/vault/migrate.py tests/aiplatform/test_vault_migrate_render.py
  - ruff format --check src/aiplatform/vault/migrate.py tests/aiplatform/test_vault_migrate_render.py
---
# Vault migration: write `render`

## Goal
Write `render` in `src/aiplatform/vault/migrate.py` exactly as its docstring says, and tests
in a new file `tests/aiplatform/test_vault_migrate_render.py`. Then delete the `_not_written`
helper and `NoReturn` import from that file.

## How to work
- Read `sed -n 1,80p src/aiplatform/vault/migrate.py` and the `render` function (grep for
  `def render`). Call `slug` and `front_matter` (already written); do not change them.
- The source columns (personal.db): cases `id, domain, title, status, due, next_action,
  updated`; obligations `id, domain, title, rule, lead_days, next_due, asset_id`; assets
  `id, domain, kind, name, details_json, warranty_end, odometer`; projects `id, domain,
  name, status, due, updated`; leads `id, domain, name, status, notes, updated`. Rows are
  plain dicts in tests.
- For the round-trip test use `from aiplatform.vault.notes import parse_note`.
- Replace ONLY the `_ = (...)` and `_not_written("...")` lines of the function(s) you write.
  Do not change docstrings, signatures, constants or other functions:
  `tests/aiplatform/test_vault_interfaces.py` pins them and fails if you do.
- Standard library only. Small private helpers are fine (keep ruff's complexity under 10).
- Every test has a one-line docstring and `-> None`, and checks exact values.
- Run `ruff format` on your files before finishing.

## Tests (about 10)
1. A case `{"id": "c1", "domain": "home", "title": "Fix roof", "status":
   "waiting_on_third_party", "due": "2026-12-20T00:00", "next_action": "Call roofer",
   "updated": "2026-12-17T10:00:00"}` gives rel `"notes/cases/fix-roof-c1.md"` and text whose
   front matter has type task, area home-yard, status waiting, due 2026-12-20, next_action,
   updated 2026-12-17T10:00, then `# Fix roof`, the body, and the last line
   `Migrated from personal.db cases c1.`
2. Every case status maps as STATUS_FOR_CASE (parametrize).
3. A restricted or unknown domain ("finance", "nope") raises MigrationError.
4. An obligation with asset_id "a1" and `asset_slugs={"a1": "honda-crv-a1"}` has
   `asset: honda-crv-a1`, `repeat`, `lead_days`; an unknown asset_id leaves asset out.
5. An asset's body lists details_json keys sorted, then warranty_end and odometer.
6. Project status "paused" becomes someday; "weird" becomes active.
7. Lead status "won" gives done; "new" gives active.
8. Round trip: for each table's sample row, `parse_note(text, rel=rel,
   cls=DataClass.INTERNAL)` gives the same type, area, status, due and title.
9. A title with `": "` and a leading `[` survives the round trip.
