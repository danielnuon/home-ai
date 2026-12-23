---
id: rfm8-import-scan
kind: feature
risk: R1
priority: 64
steps: 80
minutes: 50
data_class: public
gates: [done:rfm4-scan-export, done:rfm13-import-records]
allowed_paths:
  - src/aiplatform/pipeline_engine/maintenance_ops.py
  - src/aiplatform/pipeline_engine/standin.py
  - src/aiplatform/pipeline_engine/local.py
  - tests/aiplatform/test_rfm8_import_scan.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm8_import_scan.py tests/aiplatform/test_engine_maintenance_ops.py
  - ruff check src/aiplatform/pipeline_engine/maintenance_ops.py src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py tests/aiplatform/test_rfm8_import_scan.py
  - ruff format --check src/aiplatform/pipeline_engine/maintenance_ops.py src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py tests/aiplatform/test_rfm8_import_scan.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/maintenance_ops.py src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py
  - pydoclint src/aiplatform/pipeline_engine/maintenance_ops.py src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py
---
# Maintenance: Brain's engine imports the newest scan

## Goal
In src/aiplatform/pipeline_engine/maintenance_ops.py let the register take in the queue's scan file when the Maintenance page asks for findings. No new process and no schedule.
- `MaintenanceOps.__init__(self, findings: Findings, scan_file: Path | None = None)`; None keeps today's behaviour.
- `_import(self) -> None`, called at the start of `_list` under `self._lock`. Open the file with `O_RDONLY | O_NOFOLLOW | O_NONBLOCK`, accept only a regular file with one link and at most `scan_export.MAX_BYTES`, and stop when its (inode, mtime_ns, size) is the one seen last time. Otherwise read it with `scan_export.from_text(text, SCAN_REPO)` (`SCAN_REPO = "home-ai"`), call `self.findings.import_scan(SCAN_REPO, records, <scanned as a datetime>, complete=not incomplete)`, and remember the stamp and the header. A missing file means no scan. Any `OSError` or `ValueError` sets the problem "unreadable", remembers the stamp so it is not retried until the file changes, and leaves the register as it was.
- `import_scan` itself refuses a scan it already has, so a restart does no harm. Its `FindingError` is a `ValueError` and counts as unreadable.
- `_list` also returns `"scan"`: None without a file, else `{"scanned", "commit", "incomplete": [...], "problem": ""}`; when unreadable, `problem` is "unreadable" and the other values are those of the last good import, or empty.
- In src/aiplatform/pipeline_engine/standin.py add `scan_file: Path | None = None` to `StandInOptions` and pass it on. In src/aiplatform/pipeline_engine/local.py set it to `Path("/var/aiplatform/localqueue/scans/home-ai.jsonl")`.

## Tests
Create tests/aiplatform/test_rfm8_import_scan.py:
Use an in-memory register with a fixed clock and files written by `scan_export.write`.
- The first list imports two findings and returns the scan header; a second list records nothing (count the calls to `import_scan`).
- A newer file with one known and one new finding: the known one keeps its id and won't-fix status, and the new one appears.
- A newer complete file without one of the findings: it leaves the list. The same file with an incomplete check: it stays.
- A new `MaintenanceOps` over the same register and file records nothing.
- A symlink, a FIFO (must not hang), an over-size file, a wrong repo and a cut-off file: `problem` is "unreadable", the register is unchanged and the list still answers.
- No file and `scan_file=None`: `scan` is None.

## Read only these
- `sed -n 1,82p src/aiplatform/pipeline_engine/maintenance_ops.py`
- `grep -n '^def \|^class \|^[A-Z_]* =' src/aiplatform/jobs/scan_export.py`
- `grep -n 'class StandInOptions' -A32 src/aiplatform/pipeline_engine/standin.py`
- `grep -n 'MaintenanceOps' src/aiplatform/pipeline_engine/standin.py`
- `sed -n '/^def build_local/,$p' src/aiplatform/pipeline_engine/local.py`
- `sed -n 1,50p tests/aiplatform/test_engine_maintenance_ops.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
