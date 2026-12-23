---
id: lr4-report
kind: feature
risk: R1
priority: 6
steps: 60
minutes: 40
data_class: public
depends_on: [lr3-compare]
allowed_paths:
  - scripts/local-coder/local_review.py
  - tests/aiplatform/test_lr4_report.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr4_report.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/local_review.py tests/aiplatform/test_lr4_report.py
  - ruff format --check scripts/local-coder/local_review.py tests/aiplatform/test_lr4_report.py
  - mypy --follow-imports=silent scripts/local-coder/local_review.py
---
# Local reviewer: the report the Owner reads

## Goal
In scripts/local-coder/local_review.py, write the bodies of `report` and `main`, delete `_not_written` (nothing uses it after this task; also drop the `NoReturn` import), and end the file with:
```python
if __name__ == "__main__":
    sys.exit(main())
```
Replace the `_ = ...` and `_not_written(...)` lines and keep the docstrings, which are the contract.

- `report`: use `compare` and `rates`. Build a list of parts and return `"\n\n".join(parts) + "\n"`. Two private helpers: one for a share (`"3 of 4 (75%)"`, `"no data yet"` when the total is 0), one for a table cell (`" ".join(str(value or "").split())`, then `|` to `/`, then cut to 120 characters). Bad-line bullets go through the cell helper too.
- Frontier ids that have no task, or a task without `local_review`, count as `no_local` in the totals and have no table row.
- `main`: `argparse` with a required `--root` (`type=Path`), read `status.json` and `FRONTIER_FILE` with `read_text()`, write the report with `sys.stdout.write`, return 0.

## Tests
Create tests/aiplatform/test_lr4_report.py. Import the module like this at the top of the test file:
```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr  # noqa: E402
```
- One exact full-text test: tasks a (`local_review` "changes", `blocks` True) and b ("approve", `blocks` False); frontier a `fix`, `confirmed` True, `defect` "x|y", and b `as_is`; compare the whole returned string with a literal. It has `- Defects it caught: 1 of 1 (100%)`, `- False alarms on good branches: 0 of 1 (0%)` and the row `| a | fix | changes | catch | x/y |`.
- No tasks and no frontier: `no data yet` twice, `- nothing reviewed yet`, `Nothing yet.`, no bad-lines section.
- Problems: the last section lists each one.
- A frontier id without a local record has no row and `- no_local: 1` is in the totals.
- A defect with a newline and 300 characters becomes one line of at most 120 characters.
- Rows are in id order whatever the input order.
- `main(["--root", str(tmp_path)])` with a `status.json` of `{"tasks": [...]}`: returns 0, prints the report (`capsys`), works without the frontier file, and the folder's file names and contents are unchanged afterwards.

## Read only these
- `sed -n '/^def compare/,$p' scripts/local-coder/local_review.py`
- `sed -n '/^import/,/^OUTCOMES/p' scripts/local-coder/local_review.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
