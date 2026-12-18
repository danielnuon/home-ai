---
id: rmd1-personal-internal-tables
kind: refactor
priority: 64
steps: 90
minutes: 45
data_class: public
gates: [phase2-validated, migration-done]
depends_on: [rmb1-brain-dropped-backends]
allowed_paths:
  - src/aiplatform/personal/
  - src/control_center/
  - tests/aiplatform/
  - tests/control_center/
  - tests/vulture_allowlist.py
  - docs/STATUS.md
checks:
  - python -m pytest -q -x tests/aiplatform tests/control_center
  - ruff check src tests
  - mypy src
---
# Pivot Phase 3 cleanup 5: retire personal.db's internal tables

## Goal
The migration run moved personal.db's internal tables (cases, obligations, assets, projects,
leads) into vault notes and Danny's data is checked. Remove the code that reads and writes those
tables. Do NOT drop tables from a live database: add no migration that deletes data. The
existing rows stay on disk as the backup.

## Find
`grep -rn "obligations\|cases\|assets\|projects\|leads" src/aiplatform/personal/*.py | grep -v "^.*#"`.
Delete the record functions, store methods and Brain backend methods for those five tables
only, and their tests. Keep the schema definitions and migrations (old databases must still
open), restricted finance, briefs, the send path and everything else in `personal/`.

`docs/STATUS.md` "3. Tune and remove": add "personal.db internal tables retired (data kept)".
