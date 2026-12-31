---
id: rfm2p-heading-needed
kind: fix
risk: R2
priority: 5
steps: 30
minutes: 25
data_class: public
depends_on: [rfm2o-one-group]
allowed_paths:
  - src/aiplatform/jobs/scan_parse.py
  - tests/aiplatform/test_rfm2_test_records.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm2_test_records.py tests/aiplatform/test_rfm2b_stable_names.py tests/aiplatform/test_rfm1_lint_records.py
  - ruff check src/aiplatform/jobs/scan_parse.py tests/aiplatform/test_rfm2_test_records.py
  - ruff format --check src/aiplatform/jobs/scan_parse.py tests/aiplatform/test_rfm2_test_records.py
  - mypy --follow-imports=silent src/aiplatform/jobs/scan_parse.py
  - pydoclint src/aiplatform/jobs/scan_parse.py
---
# Read no pytest findings without the summary heading

## Goal
When pytest output has no "short test summary info" heading, `pytest_records` in src/aiplatform/jobs/scan_parse.py reads every line, so a captured log line such as `FAILED x.py::t - boom` from a run that was cut off becomes a finding. Task rfm2c asked for no records in that case, but kept the old behaviour and a test that expects it. The script returns no records without a heading, removes the unused `_HEADING` pattern, and turns that one test around; that change is intended. It removes assertions, so this task is R2 and an independent reviewer reads it. Run this script:
```python
from pathlib import Path

edits = {
    "src/aiplatform/jobs/scan_parse.py": [
        ('_HEADING = re.compile(r"^={2,}\\s*(.+?)\\s*={2,}$")\n\n\n', "", 1),
        (
            "    are ignored even if they look like ``FAILED`` or ``ERROR`` lines.\n",
            "    are ignored even if they look like ``FAILED`` or ``ERROR`` lines, and\n    without a heading there are no records: the run was cut off.\n",
            1,
        ),
        (
            "    for i, raw_line in enumerate(lines):\n        # Skip lines at or before the last heading\n        if heading_idx >= 0 and i <= heading_idx:\n            continue\n\n        line = _scrub(raw_line)\n",
            "    if heading_idx < 0:\n        return ()\n\n    for raw_line in lines[heading_idx + 1 :]:\n        line = _scrub(raw_line)\n",
            1,
        ),
    ],
    "tests/aiplatform/test_rfm2_test_records.py": [
        (
            '    def test_missing_heading_still_works(self) -> None:\n        """Without a heading, all FAILED/ERROR lines are processed."""\n        text = "FAILED tests/x.py::test_a - assertion failed"\n        records = pytest_records(text, "test-repo")\n        assert len(records) == 1\n        rec = records[0]\n        assert rec.rule == "pytest:test_a"\n        assert rec.detail == "assertion failed"\n',
            '    def test_missing_heading_gives_no_records(self) -> None:\n        """Without a heading the run was cut off, and such lines are captured logs."""\n        text = "FAILED tests/x.py::test_a - logged\\nERROR tests/x.py - logged"\n        assert pytest_records(text, "test-repo") == ()\n',
            1,
        )
    ],
}
for name, pairs in edits.items():
    path = Path(name)
    text = path.read_text()
    for old, new, times in pairs:
        assert text.count(old) == times, old
        text = text.replace(old, new)
    path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found the expected number of times. Change a listed file only this way: never write an existing file out again with `cat >`.
- Then run the checks. When all pass, submit.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
