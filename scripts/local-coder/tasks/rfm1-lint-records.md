---
id: rfm1-lint-records
kind: feature
risk: R1
priority: 62
steps: 70
minutes: 45
data_class: public
depends_on: [mt5-normalized-scans]
allowed_paths:
  - src/aiplatform/jobs/scan_batch.py
  - src/aiplatform/jobs/scan_parse.py
  - tests/aiplatform/test_mt4_scan_matrix.py
  - tests/aiplatform/test_rfm1_lint_records.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm1_lint_records.py tests/aiplatform/test_mt4_scan_matrix.py
  - ruff check src/aiplatform/jobs/scan_batch.py src/aiplatform/jobs/scan_parse.py tests/aiplatform/test_mt4_scan_matrix.py tests/aiplatform/test_rfm1_lint_records.py
  - ruff format --check src/aiplatform/jobs/scan_batch.py src/aiplatform/jobs/scan_parse.py tests/aiplatform/test_mt4_scan_matrix.py tests/aiplatform/test_rfm1_lint_records.py
  - mypy --follow-imports=silent src/aiplatform/jobs/scan_batch.py src/aiplatform/jobs/scan_parse.py
  - pydoclint src/aiplatform/jobs/scan_batch.py src/aiplatform/jobs/scan_parse.py
---
# Maintenance: read ruff and mypy output into findings

## Goal
1. In src/aiplatform/jobs/scan_batch.py change the ruff check's argv to `("ruff", "check", "--output-format", "concise", ".")`, so each finding is one line. Update the expected argv in tests/aiplatform/test_mt4_scan_matrix.py. Nothing else there changes.
2. Create src/aiplatform/jobs/scan_parse.py with `ruff_records(text: str, repo: str) -> tuple[FindingRecord, ...]` and `mypy_records(text: str, repo: str) -> tuple[FindingRecord, ...]`.
   - A ruff line is `path:line:col: CODE message`. ruff puts `[*] ` before the message when it has a fix: leave that out of the title. A syntax error has `invalid-syntax:` in place of the code: use the code `invalid-syntax`. A mypy line is `path:line: error: message  [code]` or `path:line:col: error: ...`; only `error` lines count, and a missing code is "misc". Lines of any other shape are ignored (summaries, notes).
   - One finding per file and code, in first-seen order, so a finding keeps its identity when lines move: `rule` is `ruff:CODE` or `mypy:code`, `location` is the path only, `title` is the first message, `evidence` holds the first 10 distinct whole lines, `detail` is `f"{n} places"` ("1 place" for one).
   - Scores (severity, confidence, blast_radius, effort): ruff codes starting with S are category `security` 4, 3, 2, 2; `invalid-syntax` `bug` 5, 5, 3, 1; other ruff codes `readability` 2, 5, 1, 1; mypy `bug` 3, 4, 2, 2.
   - Scanner text is untrusted. Build each record as a dict and pass it through `aiplatform.maintenance.findings.parse_record(json.dumps(record, ensure_ascii=False), repo)`, so every bound and the path check apply. First replace control characters with spaces and cut title, rule and evidence to `LIMITS`. A record `parse_record` refuses is dropped.
Pure functions: no files and no commands.

## Tests
Create tests/aiplatform/test_rfm1_lint_records.py:
- Two ruff lines with one code in one file make one record with two evidence lines and "2 places"; another code or file makes another record.
- The same input with every line number moved by 5 has the same fingerprints.
- S105 is `security`, E501 `readability`; a mypy error with a code, without one, and with a column all parse; `note:` lines and "Found 3 errors" are ignored.
- `a.py:1:1: F401 [*] unused` has the title "unused"; `a.py:3:5: invalid-syntax: Expected ')'` is a `bug` with rule `ruff:invalid-syntax`.
- Ten 500-character evidence lines of emoji still give a record.
- Dropped: `/etc/x.py:1:1: E501 m` and `../x.py:1:1: E501 m`.
- A 5,000-character message is cut and accepted; 12 places keep 10 evidence lines and say "12 places"; a bidirectional override in a message does not raise.
- Hypothesis (at most 150 examples): any text returns a tuple and never raises.

## Read only these
- `cat src/aiplatform/jobs/scan_batch.py`
- `sed -n 46,110p src/aiplatform/maintenance/findings.py`
- `sed -n '/^def parse_record/,/^class Findings/p' src/aiplatform/maintenance/findings.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
