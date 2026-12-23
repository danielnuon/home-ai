---
id: rfm13-import-records
kind: feature
risk: R1
priority: 63
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/maintenance/findings.py
  - tests/aiplatform/test_rfm13_import_records.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm13_import_records.py tests/aiplatform/test_maintenance_register.py tests/aiplatform/test_engine_maintenance_ops.py
  - ruff check src/aiplatform/maintenance/findings.py tests/aiplatform/test_rfm13_import_records.py
  - ruff format --check src/aiplatform/maintenance/findings.py tests/aiplatform/test_rfm13_import_records.py
  - mypy --follow-imports=silent src/aiplatform/maintenance/findings.py
  - pydoclint src/aiplatform/maintenance/findings.py
---
# Maintenance: take in one whole scan

## Goal
In src/aiplatform/maintenance/findings.py add `Findings.import_scan(self, repo: str, records: Iterable[FindingRecord], scanned: datetime, *, complete: bool) -> bool`. Move the body of `record` that runs inside its transaction into a private helper `_record(finding, now)`, so `record` behaves exactly as before and both methods share it.
In one `with self._write():` block, `import_scan`:
- returns False and changes nothing when `scanned` is not later than the newest `last_seen` of `repo` (compare as datetimes), so one scan never counts twice;
- records each distinct fingerprint once with `scanned.astimezone(UTC).isoformat()` in place of now, the form `record` stores. A record of another repo raises `FindingError`, and the whole import is rolled back;
- when `complete` is true, closes what the scan no longer sees: every finding of `repo` in status `open` or `unconfirmed` whose `last_seen` is older than `scanned` becomes `fixed`, with `reason = "not in the scan of <date>"`, `link = NULL` and `updated` now. `record` already reopens a fixed finding that is seen again. Other statuses stay. An incomplete scan closes nothing, because a check that did not finish says nothing;
- returns True.
`scanned` must have a time zone and not be more than one hour after `self.clock()`, else `FindingError`: a wrong future time would block every later scan. `MOVES` stays as it is; say in the class docstring that a complete scan is the one other way to `fixed`. Say in the method's docstring that closing unseen findings is right only while the scan is the register's only source.

## Tests
Create tests/aiplatform/test_rfm13_import_records.py:
Use an in-memory register with a clock you control.
- Two findings go in with `first_seen` and `last_seen` equal to the scan's time. The same scan again returns False and changes no row; so does an older one.
- A later complete scan without one of them: that one is `fixed` with the reason, the other is `open`. A third scan that has it again: `open`, "seen again after fix".
- The same later scan with `complete=False` closes nothing.
- `wont-fix`, `proposed` and `fix-in-review` findings that are not seen keep their status. An `unconfirmed` one is closed. Another repo's findings stay.
- A complete scan without records closes every open finding.
- A record of another repo as the last item: FindingError, and no row changed. A naive time and one two hours ahead: FindingError.
- A scan time with the offset -08:00 is stored in UTC.
- Repeated fingerprints in one scan make one row.

## Read only these
- `sed -n '/^class Findings/,/    def register/p' src/aiplatform/maintenance/findings.py`
- `sed -n 25,46p src/aiplatform/maintenance/findings.py`
- `sed -n 1,40p tests/aiplatform/test_maintenance_register.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
