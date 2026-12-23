---
id: lr4a-report-text
replaces: [lr4-report]
kind: feature
risk: R1
priority: 2
steps: 45
minutes: 45
data_class: public
depends_on: [lr3-compare]
allowed_paths:
  - scripts/local-coder/local_review.py
  - tests/aiplatform/test_lr4a_report_text.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr4a_report_text.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/local_review.py tests/aiplatform/test_lr4a_report_text.py
  - ruff format --check scripts/local-coder/local_review.py tests/aiplatform/test_lr4a_report_text.py
  - mypy --follow-imports=silent scripts/local-coder/local_review.py
---
# Local reviewer: the text of the report

## Goal
In scripts/local-coder/local_review.py, write the body of `report` only. Replace its `_ = ...` and `_not_written(...)` lines and keep the docstring, which is the contract. Leave `main` and `_not_written` alone: another task does them.

Add two private helpers above `report`, each with a docstring that has Args and Returns:
- `_share(pair: tuple[int, int]) -> str`: "no data yet" when the second number is 0, otherwise `f"{n} of {of} ({round(100 * n / of)}%)"`.
- `_cell(value: object) -> str`: `" ".join(str(value or "").split()).replace("|", "/")[:120]`.

Steps in `report`:
1. `by_id` maps each task's `id` to its `local_review`. `results` is a list of `(id, compare(frontier[id], by_id.get(id)))` for the ids of `sorted(frontier)`.
2. `found = rates(result for _, result in results)`. The three bullets come from `found["caught"]`, `found["false_alarms"]` and the count of "to_confirm".
3. Totals: one bullet per entry of `OUTCOMES` with a count above 0, or `- nothing reviewed yet` when no entry has one.
4. Rows: only ids whose `by_id` value is not empty. Every cell goes through `_cell`.
5. `parts` is a list of blocks: each heading is a block, each list or table is one block (its lines joined with a line break). Return `"\n\n".join(parts) + "\n"`.
6. With `problems`, add the heading and one bullet each, through `_cell`.

## Tests
Create tests/aiplatform/test_lr4a_report_text.py. Import the module like this at the top of the test file:
```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr  # noqa: E402
```
Use this data and this exact text in the first test:
```python
TASKS = [
    {"id": "b", "local_review": {"verdict": "approve", "blocks": False}},
    {"id": "a", "local_review": {"verdict": "changes", "blocks": True}},
]
FRONTIER = {
    "b": {"id": "b", "verdict": "as_is"},
    "a": {"id": "a", "verdict": "fix", "confirmed": True, "defect": "x|y"},
}
EXPECTED = """# Local reviewer compared with the frontier reviews

- Defects it caught: 1 of 1 (100%)
- False alarms on good branches: 0 of 1 (0%)
- Waiting for someone to compare the findings: 0

## Totals

- agree: 1
- catch: 1

## By task

| Task | Frontier | Local | Result | Defect |
|---|---|---|---|---|
| a | fix | changes | catch | x/y |
| b | as_is | approve | agree |  |
"""
```
- `lr.report(TASKS, FRONTIER, []) == EXPECTED`.
- `lr.report([], {}, [])`: "no data yet" twice, "- nothing reviewed yet", "Nothing yet." and no "could not be read".
- `lr.report(TASKS, FRONTIER, ["line 3: not JSON"])` equals EXPECTED plus `"\n## Lines that could not be read\n\n- line 3: not JSON\n"`.

## Read only these
- `sed -n '/^OUTCOMES/,/^"""/p;/^def report/,/^def main/p' scripts/local-coder/local_review.py`
- `sed -n '/^def compare/,/^    """$/p;/^def rates/,/^    """$/p' scripts/local-coder/local_review.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
