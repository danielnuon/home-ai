---
id: fg7-slop-report-fixes
kind: rework
risk: R1
priority: 6
steps: 50
minutes: 40
data_class: public
depends_on: [fg2-slop-report]
allowed_paths:
  - tests/aiplatform/test_fg2_slop_report.py
  - scripts/local-coder/slop_gate.py
checks:
  - python -m pytest -q tests/aiplatform/test_fg2_slop_report.py
  - ruff check tests/aiplatform/test_fg2_slop_report.py scripts/local-coder/slop_gate.py
  - ruff format --check tests/aiplatform/test_fg2_slop_report.py scripts/local-coder/slop_gate.py
  - mypy --follow-imports=silent scripts/local-coder/slop_gate.py
  - pydoclint scripts/local-coder/slop_gate.py
---
# Fix the slop report's docstring and its empty non-Python test

## Goal
Two review findings on the branch this task extends.
1. The `Raises:` section of `report` in scripts/local-coder/slop_gate.py (a new file from the task this one extends) says ValueError is raised for a file that does not parse. That is false: the function catches it and records `(path, 0, "parse")`. Delete the whole `Raises:` section. Keep the sentence "Unexpected errors are propagated." Change nothing else in that file.
2. `test_non_python_path_ignored` in tests/aiplatform/test_fg2_slop_report.py passes even when the `.py` filter is removed, because "hello" is valid clean Python. Use the source "# TODO fix this\ndef broken(\n" for these paths together: "readme.txt", "notes.md", "script.pyc", "py". The result must be ().
Also add one test: monkeypatch `slop_gate.check_source` to raise RuntimeError("boom") and assert `report({"a.py": "x = 1\n"})` raises RuntimeError.

## Read only these
- `sed -n 12,39p scripts/local-coder/slop_gate.py`
- `sed -n 1,44p tests/aiplatform/test_fg2_slop_report.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit tests/aiplatform/test_factory_contracts.py.

## Done when
All checks pass.
