---
id: rmp1-engine-work-items
kind: refactor
priority: 60
steps: 90
minutes: 45
data_class: public
gates: [phase2-validated]
allowed_paths:
  - src/aiplatform/pipeline_engine/
  - src/control_center/backends/engine/
  - src/control_center/wiring.py
  - src/control_center/app.py
  - tests/aiplatform/
  - tests/control_center/
  - tests/vulture_allowlist.py
  - docs/STATUS.md
checks:
  - test ! -e src/aiplatform/pipeline_engine/work_item_endpoints.py
  - test ! -e src/aiplatform/pipeline_engine/maintenance_ops.py
  - "! grep -rn 'work_item_endpoints\|maintenance_ops\|WorkItemOps\|MaintenanceOps' src tests --include=*.py"
  - python -m pytest -q -x tests/aiplatform tests/control_center
  - ruff check src tests
  - mypy src
---
# Pivot Phase 3 cleanup 1: remove the engine's work-item and maintenance ops

## Goal
The pivot (decision 251) froze Phases 11 to 15. Their engine endpoints are now removed.
Delete the code below and every reference to it. Do not add anything new.

## Delete these files
- `src/aiplatform/pipeline_engine/work_item_endpoints.py`
- `src/aiplatform/pipeline_engine/maintenance_ops.py`
- `src/control_center/backends/engine/work_items.py`
- `src/control_center/backends/engine/maintenance.py`
- `tests/aiplatform/test_engine_maintenance_ops.py`
- `tests/aiplatform/test_engine_work_item_wiring.py`
- `tests/aiplatform/test_work_item_endpoints.py`
- `tests/aiplatform/test_work_item_ops_detail.py`
- `tests/aiplatform/test_work_item_ops_detail_b.py`
- `tests/aiplatform/test_work_item_ops_summary.py`

## Then fix the references
- `src/aiplatform/pipeline_engine/standin.py`: remove the imports of `WorkItems`, `Findings`
  and `MaintenanceOps` and the code that builds or serves them (`grep -n "WorkItem\|Findings\|Maintenance" src/aiplatform/pipeline_engine/standin.py`).
  The stand-in must still serve every other op.
- Brain: `grep -rn "engine.work_items\|engine.maintenance\|EngineMaintenance\|EngineWorkItems" src/control_center`.
  Where `wiring.py` or `app.py` picks the engine backend for work items or maintenance, use the
  mock backend it already uses when the engine is off (the pages are not built and are hidden).
- `tests/aiplatform/test_phase11_interfaces.py`: remove only the entries for the deleted modules.
- `tests/vulture_allowlist.py`: remove lines that name deleted code.
- `docs/STATUS.md`: in the "3. Tune and remove" row, add "engine work-item and maintenance ops removed".

## Rules
- Delete; never rewrite a kept function's behaviour.
- If a kept test fails only because it used a deleted op as an example, change the example to
  another op that still exists.
