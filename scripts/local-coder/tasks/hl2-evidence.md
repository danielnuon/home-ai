---
id: hl2-evidence
kind: feature
risk: R1
priority: 7
steps: 70
minutes: 45
data_class: public
depends_on: [hl1-signature]
allowed_paths:
  - scripts/local-coder/heal.py
  - tests/aiplatform/test_hl2_evidence.py
checks:
  - python -m pytest -q tests/aiplatform/test_hl2_evidence.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/heal.py tests/aiplatform/test_hl2_evidence.py
  - ruff format --check scripts/local-coder/heal.py tests/aiplatform/test_hl2_evidence.py
  - mypy --follow-imports=silent scripts/local-coder/heal.py
  - pydoclint scripts/local-coder/heal.py
---
# Self-healing helpers: `evidence`

## Goal
Write the body of `evidence` in scripts/local-coder/heal.py, exactly as the docstring says. Delete only that function's `_ = ...` and `_not_written(...)` lines and its `# noqa: DOC502 ...` comment if it has one. Do not change any docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Standard library only. Leave `_not_written` defined.

Create tests/aiplatform/test_hl2_evidence.py. Load the module the way tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import heal`. Tests:
- A short output (under OUTPUT_CAP) gives head == redact(output) and tail == "".
- An output of OUTPUT_CAP + 10 characters gives head of the first OUTPUT_CAP and tail of the last OUTPUT_CAP, both passed through redact (use a redact that upper-cases, and one that replaces "secret" with "[r]").
- first_error picks "E   assert 1 == 2" over an earlier plain line; picks a line containing "ERROR" or "Failed" (case-insensitive); falls back to the first non-blank line; is "" for blank output; is redacted.
- signature uses the unredacted line: equal to heal.signature(check, line) even when redact changes the line.
- time is now.isoformat() for a timezone-aware datetime; version is 1; the keys are exactly the documented ten.
- evidence takes command onwards as keyword-only arguments (calling it with all positional raises TypeError).

## Read only these
- `sed -n 1,45p scripts/local-coder/heal.py`
- `sed -n '/^def evidence(/,/^def [a-z]/p' scripts/local-coder/heal.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
