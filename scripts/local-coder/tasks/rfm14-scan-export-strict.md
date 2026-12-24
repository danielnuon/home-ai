---
id: rfm14-scan-export-strict
kind: fix
risk: R1
priority: 62
steps: 50
minutes: 35
data_class: public
depends_on: [rfm4-scan-export]
allowed_paths:
  - src/aiplatform/jobs/scan_export.py
  - tests/aiplatform/test_rfm14_scan_export_strict.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm14_scan_export_strict.py tests/aiplatform/test_rfm4_scan_export.py
  - ruff check src/aiplatform/jobs/scan_export.py tests/aiplatform/test_rfm14_scan_export_strict.py
  - ruff format --check src/aiplatform/jobs/scan_export.py tests/aiplatform/test_rfm14_scan_export_strict.py
  - mypy --follow-imports=silent src/aiplatform/jobs/scan_export.py
  - pydoclint src/aiplatform/jobs/scan_export.py
---
# Maintenance: close three gaps in the scan export file

## Why
In src/aiplatform/jobs/scan_export.py, `$` in a pattern also matches before a final newline, so a commit of 40 hex characters plus "\n" is accepted, and so is an `incomplete` entry "a\n". `write` saves exports that `from_text` then refuses, and it calls `os.write` once, which may write only part of the text.

## Do
1. In `_validate_commit`, `_validate_scanned` and `_validate_incomplete` call `.fullmatch(...)` instead of `.match(...)`.
2. In `write`, right after `text = to_text(export)`, call `from_text(text, export.repo)`, so an export that cannot be read back raises `ValueError` before any file is made. The result is not used.
3. In `write`, replace the single `os.write` call with a loop that writes the encoded bytes until none are left: `os.write` returns how many bytes it wrote.

## Tests
Create tests/aiplatform/test_rfm14_scan_export_strict.py. Use `tmp_path` and `monkeypatch`. Build a good `ScanExport` with one `FindingRecord` and change one field at a time with `dataclasses.replace`.
- `from_text(to_text(e), e.repo)` raises ValueError for a commit of `"a" * 40 + "\n"`, an `incomplete` of `("a\n",)` and a `scanned` with a final "\n".
- `write` with a commit of "short" raises ValueError, an older file at the path keeps its text and the folder holds nothing else.
- With `os.write` patched to write at most 10 bytes per call (keep the real function and call it with `data[:10]`), the file `write` leaves reads back equal to the export.
- Text of exactly `MAX_BYTES` bytes does not fail with "MAX_BYTES" and one byte more does: pad with "x" and compare the error message.
- Hypothesis, at most 50 examples: `from_text(to_text(e), e.repo) == e`, with title and detail from `st.text(st.characters(codec="utf-8", exclude_categories=["Cc", "Cf", "Cs"]), min_size=1, max_size=50).map(str.strip).filter(bool)`, the four scores from `st.integers(1, 5)` and 0 to 5 records.

## Read only these
- `cat src/aiplatform/jobs/scan_export.py`
- `sed -n 1,68p tests/aiplatform/test_rfm4_scan_export.py`

## Boundaries
Edit the source file in place; never rewrite a file you have only partly read. Only the listed paths. Do not change the existing tests: they must still pass. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
