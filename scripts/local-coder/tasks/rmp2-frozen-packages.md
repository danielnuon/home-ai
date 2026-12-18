---
id: rmp2-frozen-packages
kind: refactor
priority: 61
steps: 90
minutes: 45
data_class: public
gates: [phase2-validated]
depends_on: [rmp1-engine-work-items]
allowed_paths:
  - src/aiplatform/development/
  - src/aiplatform/ideation/
  - src/aiplatform/maintenance/
  - src/aiplatform/pipeline_engine/
  - src/control_center/
  - tests/aiplatform/
  - tests/control_center/
  - tests/vulture_allowlist.py
  - docs/STATUS.md
checks:
  - test -f src/aiplatform/development/slop_check.py
  - test ! -e src/aiplatform/ideation
  - test ! -e src/aiplatform/maintenance
  - test ! -e src/aiplatform/development/work_items.py
  - "! grep -rn 'aiplatform.ideation\|aiplatform.maintenance\|development.work_items\|development.forge\|development.conformance\|development.docs_checks\|development.review_requests\|development.lifecycle\|development._stub' src tests --include=*.py"
  - python -m pytest -q -x tests/aiplatform tests/control_center
  - ruff check src tests
  - mypy src
---
# Pivot Phase 3 cleanup 2: remove the frozen Phase 11-15 packages

## Goal
Delete the frozen packages (decision 251). `development/slop_check.py` STAYS: it moves into the
CI gate and its tests (`tests/aiplatform/test_slop_*.py`) stay.

## Delete
- `src/aiplatform/ideation/` (whole folder) and `tests/aiplatform/test_ideation_*.py`
- `src/aiplatform/maintenance/` (whole folder) and `tests/aiplatform/test_maintenance_*.py`
- In `src/aiplatform/development/`: every file except `__init__.py` and `slop_check.py`
  (`_stub.py`, `conformance.py`, `docs_checks.py`, `forge.py`, `lifecycle.py`,
  `review_requests.py`, `work_items.py`).
- Their tests: `test_conformance_*.py`, `test_development_*.py`, `test_docs_adr_numbering.py`,
  `test_docs_frontmatter_problems.py`, `test_docs_frontmatter_split.py`, `test_docs_headings.py`,
  `test_docs_sections.py`, `test_forge_*.py`, `test_gate_checklists.py`,
  `test_project_doc_templates.py`, `test_review_*.py` (all in `tests/aiplatform/`).
  Before deleting each test file, `grep -n "^from\|^import" <file>`: delete it only if it
  imports a deleted module. Keep any that do not.
- `tests/aiplatform/test_phase11_interfaces.py`: delete the whole file if every module it pins
  is gone; otherwise remove only the deleted modules' entries.

## Then fix the references
`grep -rn "development\.\|ideation\|aiplatform.maintenance" src tests --include=*.py`.
If `slop_check.py` imports from `_stub.py` or another deleted file, copy just that helper into
`slop_check.py`. Remove references in Brain (`src/control_center`) only where they import a
deleted module; leave pages and contracts alone. Remove vulture allowlist lines for deleted
code. `docs/STATUS.md` "3. Tune and remove" row: add "frozen Phase 11-15 packages removed (slop
check kept)".
