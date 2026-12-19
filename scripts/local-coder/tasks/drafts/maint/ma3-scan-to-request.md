---
id: ma3-scan-to-request
kind: feature
priority: 35
steps: 40
minutes: 25
data_class: public
allowed_paths:
  - src/aiplatform/maintenance/scan.py
  - tests/aiplatform/test_maint_scan_to_request.py
depends_on:
  - ma2-scan-run-check
checks:
  - python -m pytest -q tests/aiplatform/test_maint_scan_to_request.py
  - ruff check src/aiplatform/maintenance/scan.py tests/aiplatform/test_maint_scan_to_request.py
  - ruff format --check src/aiplatform/maintenance/scan.py tests/aiplatform/test_maint_scan_to_request.py
---
# Scan to_request: format a finding as factory request text

## Goal
Write the body of `to_request()` in `src/aiplatform/maintenance/scan.py` exactly as its docstring says.
It returns a plain-text factory REQUEST with title, the finding, and the failing test name as
the requirement. Create `tests/aiplatform/test_maint_scan_to_request.py` with the tests below.

## Read only these
- `sed -n '/^def to_request(/,/^$/p' src/aiplatform/maintenance/scan.py` (the to_request stub).
- `sed -n '/^class FindingRecord/,/^def /p' src/aiplatform/maintenance/findings.py` (FindingRecord fields).

## Rules
- Do not change any docstring, signature, constant or dataclass. In `to_request()` remove only the
  `_not_written(...)` line and replace with the implementation.
- Standard library only. No network, no new files other than the test file.
- The request text format:
  - Line 1: `# <title>`
  - Line 2: blank
  - Line 3: `## Finding`
  - Line 4: blank
  - Line 5: `rule: <rule>`
  - Line 6: `category: <category>`
  - Line 7: `location: <location>`
  - Line 8: `severity: <severity>`
  - Line 9: blank
  - Line 10: `## Requirement`
  - Line 11: blank
  - Line 12: `test: <location>` (the failing test name from location)
- The function returns plain text, not a queue spec. No front matter, no persona, no allowed paths.

## Tests to write
1. A FindingRecord with `title="R001 unused"`, `rule="R001"`, `category="style"`,
   `location="src/a.py:10"`, `severity=1` produces the correct text format.
2. The title line starts with `# R001 unused`.
3. The requirement line is `test: src/a.py:10`.
4. A runner-error FindingRecord with `title="ruff"`, `rule="runner-error"`,
   `category="error"`, `location=""`, `severity=0` produces the correct format.
5. The requirement line for runner-error is `test: ` (empty location).
6. The output ends with exactly one newline.
7. The output contains exactly the fields: rule, category, location, severity.
8. A FindingRecord with `title="M001 type error"`, `rule="M001"`, `category="type"`,
   `location="src/b.py:20"`, `severity=2` produces the correct format.
9. The output is a string, not None.
10. Two different findings produce different request texts.
