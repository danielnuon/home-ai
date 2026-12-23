---
id: rfm4-scan-export
kind: feature
risk: R1
priority: 63
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/jobs/scan_export.py
  - tests/aiplatform/test_rfm4_scan_export.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm4_scan_export.py
  - ruff check src/aiplatform/jobs/scan_export.py tests/aiplatform/test_rfm4_scan_export.py
  - ruff format --check src/aiplatform/jobs/scan_export.py tests/aiplatform/test_rfm4_scan_export.py
  - mypy --follow-imports=silent src/aiplatform/jobs/scan_export.py
  - pydoclint src/aiplatform/jobs/scan_export.py
---
# Maintenance: the scan export file

## Goal
Create src/aiplatform/jobs/scan_export.py: the file one scan leaves for Brain. Line 1 is a JSON header, every other line one record in the form `findings.parse_record` reads.
- `VERSION = 1`, `MAX_BYTES = 5_000_000`, `MAX_RECORDS = 2_000`.
- Frozen dataclass `ScanExport(repo: str, commit: str, scanned: str, incomplete: tuple[str, ...], records: tuple[FindingRecord, ...])`.
- `to_text(export: ScanExport) -> str`: the header `{"version", "repo", "commit", "scanned", "incomplete", "count"}`, then each record's fields without `repo`. `json.dumps(..., sort_keys=True, ensure_ascii=False)`, because escapes would push a valid record over `parse_record`'s line limit. One final newline.
- `from_text(text: str, repo: str) -> ScanExport`: splits on "\n" only (never `splitlines`, which also cuts at U+2028) and raises `ValueError` for text over `MAX_BYTES`, a header that is not an object with exactly those keys, `version` other than the int 1 (True is refused), a `repo` other than the argument, a `commit` that is not 40 lower-case hex characters, a `scanned` that is not an ISO time with an offset, `incomplete` that is not a list of at most 20 strings of 1 to 40 characters from `[a-z0-9-]`, a `count` that is not an int equal to the number of record lines, or more than `MAX_RECORDS`. Each record goes through `parse_record(line, repo)`; its `FindingError` is a `ValueError` and propagates, so a file is accepted whole or not at all.
- `write(path: Path, export: ScanExport) -> None`: atomic (temporary file in the same folder, mode 0o640, fsync, `os.replace`), and removes the temporary file on failure.

## Tests
Create tests/aiplatform/test_rfm4_scan_export.py:
- `from_text(to_text(e), e.repo) == e` for a hand-made export and, with Hypothesis (at most 100 examples), for exports built from valid field values.
- Every refusal above has a case. A cut-off file (last line missing) is refused through `count`.
- A record whose title holds U+2028 and one with 4,000 non-ASCII characters of detail survive the round trip.
- One bad record line refuses the file.
- `write` replaces an older file and gives mode 0o640; when `os.replace` raises, the old file and no temporary file remain.

## Read only these
- `sed -n 72,110p src/aiplatform/maintenance/findings.py`
- `sed -n '/^def parse_record/,/^class Findings/p' src/aiplatform/maintenance/findings.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
