---
id: hl3-triage
kind: feature
risk: R1
priority: 7
steps: 70
minutes: 45
data_class: public
depends_on: [hl2-evidence]
allowed_paths:
  - scripts/local-coder/heal.py
  - tests/aiplatform/test_hl3_triage.py
checks:
  - python -m pytest -q tests/aiplatform/test_hl3_triage.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/heal.py tests/aiplatform/test_hl3_triage.py
  - ruff format --check scripts/local-coder/heal.py tests/aiplatform/test_hl3_triage.py
  - mypy --follow-imports=silent scripts/local-coder/heal.py
  - pydoclint scripts/local-coder/heal.py
---
# Self-healing helpers: `load_infra_patterns` and `triage`

## Goal
Write the bodies of `load_infra_patterns` and `triage` in scripts/local-coder/heal.py, exactly as the docstring says. Delete only that function's `_ = ...` and `_not_written(...)` lines and its `# noqa: DOC502 ...` comment if it has one. Do not change any docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Standard library only. Leave `_not_written` defined. Also read `cat config/factory/infra_patterns.txt` and add a test that load_infra_patterns accepts it and returns 12 patterns.

Create tests/aiplatform/test_hl3_triage.py. Load the module the way tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import heal`. Tests:
- Comments, blank lines and surrounding spaces are skipped; patterns come back lowercased in file order; "Connection Refused" twice keeps one.
- A 3-character pattern on line 4 raises ValueError whose message contains "line 4".
- triage("...Connection refused by host", ["connection refused"]) is "infra"; unrelated output is "real"; an empty pattern list always gives "real".
- The real file: "E: Unable to locate package fonts-unifont" is "infra"; "AssertionError: 1 != 2" is "real".

## Read only these
- `sed -n 1,45p scripts/local-coder/heal.py`
- `sed -n '/^def load_infra_patterns(/,/^def [a-z]/p' scripts/local-coder/heal.py`
- `sed -n '/^def triage(/,/^def [a-z]/p' scripts/local-coder/heal.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
