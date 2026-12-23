---
id: lr4e-row-found
kind: tests
risk: R1
priority: 2
steps: 20
minutes: 15
data_class: public
depends_on: [lr4c-report-real-tasks]
allowed_paths:
  - tests/aiplatform/test_lr4b_report_main.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr4b_report_main.py
  - ruff check tests/aiplatform/test_lr4b_report_main.py
  - ruff format --check tests/aiplatform/test_lr4b_report_main.py
---
# Local reviewer: a test that passes without its row

## Goal
In tests/aiplatform/test_lr4b_report_main.py, `test_report_defect_with_linebreak` looks for the row of task `a` in a loop. When the report has no such row, the loop ends and the test passes. Make it need exactly one row. Run this script:
```python
from pathlib import Path

path = Path("tests/aiplatform/test_lr4b_report_main.py")
text = path.read_text()
old = """    lines = output.split("\\n")
    for line in lines:
        if line.startswith("| a |"):
            row = line.split("|")
            assert row[5].strip() == "a" * 50 + " " + "b" * 69
            break
"""
new = """    (row,) = [line for line in output.split("\\n") if line.startswith("| a |")]
    assert row.split("|")[5].strip() == "a" * 50 + " " + "b" * 69
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
No other test changes.

## Read only these
- `sed -n '/^def test_report_defect/,/^def test_report_to_confirm/p' tests/aiplatform/test_lr4b_report_main.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
