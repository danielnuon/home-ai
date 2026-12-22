---
id: mt4-record-scan-lint
kind: fix
risk: R1
priority: 20
steps: 25
minutes: 20
data_class: public
depends_on: [mt3-register-results]
allowed_paths:
  - src/aiplatform/jobs/maintenance_triage.py
checks:
  - python -m pytest -q tests/aiplatform/test_mt3_register_results.py tests/aiplatform/test_mt1_finding_queue.py tests/aiplatform/test_mt2_review_evidence.py
  - ruff check src/aiplatform/jobs/maintenance_triage.py
  - ruff format --check src/aiplatform/jobs/maintenance_triage.py
  - mypy --follow-imports=silent src/aiplatform/jobs/maintenance_triage.py
  - pydoclint src/aiplatform/jobs/maintenance_triage.py
---
# Maintenance triage: pass the docstring check

## Finding
`pydoclint src` fails on `record_scan` in src/aiplatform/jobs/maintenance_triage.py with DOC502: its docstring has a `Raises:` section, but the function has no `raise` statement.

## Goal
Delete the `Raises:` section (its heading and its lines) from `record_scan`'s docstring. The paragraph above it already says that callback exceptions propagate. Change nothing else.

## Read only these
- `sed -n '/^def record_scan(/,$p' src/aiplatform/jobs/maintenance_triage.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
