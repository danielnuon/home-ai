---
id: lr4d-report-main
replaces: [lr4b-report-main]
kind: feature
risk: R1
priority: 2
steps: 45
minutes: 45
data_class: public
depends_on: [lr4a-report-text]
allowed_paths:
  - scripts/local-coder/local_review.py
  - tests/aiplatform/test_lr4b_report_main.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr4b_report_main.py tests/aiplatform/test_lr4a_report_text.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/local_review.py tests/aiplatform/test_lr4b_report_main.py
  - ruff format --check scripts/local-coder/local_review.py tests/aiplatform/test_lr4b_report_main.py
  - mypy --follow-imports=silent scripts/local-coder/local_review.py
---
# Local reviewer: the command that prints the report

## Goal
In scripts/local-coder/local_review.py, write the body of `main`. Replace its `_ = ...` and `_not_written(...)` lines and keep the docstring, which is the contract:
1. `argparse.ArgumentParser(prog="local_review.py")` with a required `--root` (`type=Path`), then `args = parser.parse_args(argv)`.
2. `tasks = json.loads((args.root / "status.json").read_text())["tasks"]`. The frontier text is `(args.root / FRONTIER_FILE).read_text()` when that is a file, otherwise "".
3. `records, problems = frontier_records(text)`, `sys.stdout.write(report(tasks, records, problems))`, return 0.

Then delete `_not_written` and drop `NoReturn` from the typing import: nothing uses them any more. Add `import argparse` and `from pathlib import Path`. The `if __name__ == "__main__"` block is already there. In `report` change one thing only: build `by_id` with `task.get("local_review")` in place of `task["local_review"]`, which raises `KeyError` for a task that was never reviewed.

## Tests
Create tests/aiplatform/test_lr4b_report_main.py. Import the module like this at the top of the test file:
```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr  # noqa: E402
```
Tasks go in `tmp_path / "status.json"` as `{"tasks": [...]}`; frontier lines go in `tmp_path / lr.FRONTIER_FILE`.
- `lr.main(["--root", str(tmp_path)])` returns 0, and `capsys` shows exactly `lr.report(...)` for the same data. The names and contents of the folder's files are the same afterwards.
- Without the frontier file it returns 0 and prints "- nothing reviewed yet".
- A frontier file with one bad line: the output lists "- line 1: not JSON".
- `report`: a frontier id without a task, and one whose task has no `local_review`, have no table row, and the totals have "- no_local: 2".
- `report`: a `defect` of 300 letters with a line break in the middle gives one row, and its last cell has 120 characters.
- `report`: "- Waiting for someone to compare the findings: 1" for a blocking local review whose frontier record has no `confirmed`.

## Read only these
- `sed -n '/^import/,/^REVIEWERS/p;/^def _not_written/,/^def /p;/^def main/,$p' scripts/local-coder/local_review.py`
- `sed -n '/^def report/,/^    """$/p' scripts/local-coder/local_review.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
