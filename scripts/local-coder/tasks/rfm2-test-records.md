---
id: rfm2-test-records
kind: feature
risk: R1
priority: 62
steps: 70
minutes: 45
data_class: public
depends_on: [rfm1-lint-records]
allowed_paths:
  - src/aiplatform/jobs/scan_parse.py
  - tests/aiplatform/test_rfm2_test_records.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm2_test_records.py tests/aiplatform/test_rfm1_lint_records.py
  - ruff check src/aiplatform/jobs/scan_parse.py tests/aiplatform/test_rfm2_test_records.py
  - ruff format --check src/aiplatform/jobs/scan_parse.py tests/aiplatform/test_rfm2_test_records.py
  - mypy --follow-imports=silent src/aiplatform/jobs/scan_parse.py
  - pydoclint src/aiplatform/jobs/scan_parse.py
---
# Maintenance: read vulture and pytest output into findings

## Goal
Extend src/aiplatform/jobs/scan_parse.py, reusing its helpers.
- `vulture_records(text, repo)`: a line is `path:line: message (NN% confidence)`. `rule` is `vulture:` plus the message (cut to the limit), `location` the path, category `dead-code`, scores 2, 5 when NN is 100 else 3, 1, 1. `title` is the message, `detail` "", `evidence` the line without its line number, so it does not change when code moves.
- `pytest_records(text, repo)`: only lines that start with `FAILED ` or `ERROR ` in the short summary, `FAILED tests/x.py::test_a[1] - message`. The node id ends at the first " - " or the line's end and must hold "::" for FAILED. `rule` is `pytest:` plus the part after the first "::" ("collection" for an ERROR without one), `location` the path before "::", category `bug`, scores 4, 5, 3, 2, `title` `f"{node} fails"`, `detail` the message, `evidence` exactly one item: the node id. Repeated node ids give one record.
- When a rule or title is over its limit, keep its start and end it with "#" and the first 12 hex characters of the full text's SHA-256, so two long names never share a fingerprint.
- `PARSERS: dict[str, Callable[[str, str], tuple[FindingRecord, ...]]]` maps "ruff", "mypy", "vulture" and "pytest" to their functions.

## Tests
Create tests/aiplatform/test_rfm2_test_records.py:
- One vulture line at 60% and one at 100% give the documented scores; a moved line keeps the fingerprint and the evidence.
- FAILED with a message, without one, and with a parametrized id that contains spaces; ERROR for a file; a repeated line; a passed-tests summary (no records).
- The evidence of a failure is exactly the node id.
- Two 300-character test names that differ only at the end have different fingerprints.
- Unsafe paths are dropped. `set(PARSERS)` equals the names in `scan_batch.checks()`.
- Hypothesis (at most 150 examples): both functions never raise.

## Read only these
- `cat src/aiplatform/jobs/scan_parse.py`
- `sed -n 72,90p src/aiplatform/maintenance/findings.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
