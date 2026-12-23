---
id: rfm5-scan-command
kind: feature
risk: R1
priority: 64
steps: 70
minutes: 45
data_class: public
gates: [done:rfm3-scan-runner, done:rfm4-scan-export]
allowed_paths:
  - src/aiplatform/jobs/scan_cli.py
  - tests/aiplatform/test_rfm5_scan_command.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm5_scan_command.py
  - ruff check src/aiplatform/jobs/scan_cli.py tests/aiplatform/test_rfm5_scan_command.py
  - ruff format --check src/aiplatform/jobs/scan_cli.py tests/aiplatform/test_rfm5_scan_command.py
  - mypy --follow-imports=silent src/aiplatform/jobs/scan_cli.py
  - pydoclint src/aiplatform/jobs/scan_cli.py
---
# Maintenance: the scan command

## Goal
Create src/aiplatform/jobs/scan_cli.py, run as `python -m aiplatform.jobs.scan_cli --root DIR --repo NAME --commit SHA --out FILE`.
- `main(argv: list[str] | None = None, now: Callable[[], datetime] | None = None) -> int` parses the arguments, runs `scan_batch(check_runner(root, repo))`, builds a `ScanExport` (`scanned` is the start time in UTC, ISO form) and writes it with `scan_export.write`.
- Records are sorted by priority (`findings.priority` of the four scores, highest first), then fingerprint, and cut to `MAX_RECORDS`. When any were cut, "record-limit" is added to `incomplete`.
- It prints one line: `f"{len(records)} findings, incomplete: {', '.join(incomplete) or 'none'}"`. It returns 0 whenever the file was written, also when checks were incomplete, and 2 when the file could not be written or read back with `from_text` (message on stderr).
- `--repo` must fully match `[a-z0-9][a-z0-9-]{0,63}` and `--commit` 40 lower-case hex characters; argparse errors exit 2 as usual.
End the file with the usual `if __name__ == "__main__": raise SystemExit(main())`.

## Tests
Create tests/aiplatform/test_rfm5_scan_command.py:
Monkeypatch `scan_cli.check_runner` with a fake that returns scripted results per check name.
- A normal run writes a file `from_text` reads back, with the right commit, time and records; it returns 0 and prints the line.
- One check raising FileNotFoundError is listed in `incomplete`, and the result is still 0.
- More records than the limit (monkeypatch it to 3): the three highest priorities stay and "record-limit" is listed.
- A bad repo name and a bad commit exit 2; an output folder that does not exist returns 2.

## Read only these
- `cat src/aiplatform/jobs/scan_batch.py`
- `grep -n '^def \|^class \|^[A-Z_]* =' src/aiplatform/jobs/scan_export.py src/aiplatform/jobs/scan_run.py`
- `sed -n '/^def priority/,/^def action/p' src/aiplatform/maintenance/findings.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
