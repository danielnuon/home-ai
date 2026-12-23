---
id: rfm9-scan-summary
kind: feature
risk: R1
priority: 65
steps: 70
minutes: 45
data_class: public
gates: [done:rfm7-night-scan-hook, done:rfm8-import-scan]
allowed_paths:
  - src/control_center/backends/engine/maintenance.py
  - src/control_center/build.py
  - docs/STATUS.md
  - tests/control_center/test_engine_maintenance.py
  - tests/control_center/test_rfm9_scan_summary.py
checks:
  - python -m pytest -q tests/control_center/test_rfm9_scan_summary.py tests/control_center/test_page_sources.py tests/control_center/test_engine_maintenance.py
  - ruff check src/control_center/backends/engine/maintenance.py src/control_center/build.py tests/control_center/test_engine_maintenance.py tests/control_center/test_rfm9_scan_summary.py
  - ruff format --check src/control_center/backends/engine/maintenance.py src/control_center/build.py tests/control_center/test_engine_maintenance.py tests/control_center/test_rfm9_scan_summary.py
  - mypy --follow-imports=silent src/control_center/backends/engine/maintenance.py src/control_center/build.py
  - pydoclint src/control_center/backends/engine/maintenance.py src/control_center/build.py
---
# Maintenance page: say when the last scan ran

## Goal
The page's layout stays as it is; only its summary text and state notes change.
1. In src/control_center/backends/engine/maintenance.py give `overview` a second parameter `scan: dict[str, Any] | None = None`. `EngineMaintenance.maintenance` passes the engine answer's `scan` (absent means None).
   - The summary starts with what it says today for a register with rows. Without rows it starts with "No open findings" when there was a scan, and is `NO_SCANS` when there was none.
   - With a scan add `" · scanned "` and the date as `Dec 23` in the America/Los_Angeles zone. When `incomplete` is not empty add `" · incomplete: ruff, mypy"`. When `problem` is set add `" · the last scan file can't be read"`; with no good scan before it, leave the date out.
   - `NO_SCANS` becomes "No scans yet. The first one runs overnight."
   - Update the module docstring to match.
2. In src/control_center/build.py set the `/maintenance` area's `to_come` to "The weekly triage arrives with stage MT1.". The page stays partial.
3. In docs/STATUS.md, in the Phase 2 row of the table, add one sentence: the queue scans main once a night in its sandbox and Brain's Maintenance page imports the result.

## Tests
Create tests/control_center/test_rfm9_scan_summary.py:
- `overview` for: no scan and no rows; a scan without rows; a scan with rows; incomplete checks; an unreadable file with and without an earlier scan.
- 2026-12-24T05:00:00+00:00 shows as "Dec 23".
- `EngineMaintenance` over a fake endpoint whose answer has no `scan` key works.
- The page state of `/maintenance` is still "partial" and its note names the weekly triage.

## Read only these
- `sed -n 1,130p src/control_center/backends/engine/maintenance.py`
- `grep -n '"/maintenance",' -A7 src/control_center/build.py`
- `grep -n 'NO_SCANS\|overview(' -r tests/control_center`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
