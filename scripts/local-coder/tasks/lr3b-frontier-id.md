---
id: lr3b-frontier-id
kind: feature
risk: R1
priority: 1
steps: 30
minutes: 25
data_class: public
depends_on: [lr2b-read-review-faults]
allowed_paths:
  - scripts/local-coder/local_review.py
  - tests/aiplatform/test_lr3b_frontier_id.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr3b_frontier_id.py tests/aiplatform/test_lr3_compare.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/local_review.py tests/aiplatform/test_lr3b_frontier_id.py
  - ruff format --check scripts/local-coder/local_review.py tests/aiplatform/test_lr3b_frontier_id.py
  - mypy --follow-imports=silent scripts/local-coder/local_review.py
---
# Local reviewer: a frontier line's id must be text

## Goal
In scripts/local-coder/local_review.py, `frontier_records` turns the id into text before it checks it, so the number 5 is accepted as an id. It also treats a line of only spaces as bad. In `rates` two variable names are swapped; the result is right. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/local_review.py")
text = path.read_text()
old = '''        checks["id"] = bool(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", str(data.get("id", ""))))
'''
new = '''        id_val = data.get("id")
        checks["id"] = (
            isinstance(id_val, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", id_val) is not None
        )
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''        if line == "":
            continue
        try:
            data = json.loads(line)
'''
new = '''        if not line.strip():
            continue
        try:
            data = json.loads(line)
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''    caught_n = sum(1 for o in outcomes_list if o in ("catch", "miss", "wrong_reason"))
    caught_of = sum(1 for o in outcomes_list if o == "catch")
    fa_n = sum(1 for o in outcomes_list if o in ("agree", "false_alarm", "extra_catch"))
    fa_of = sum(1 for o in outcomes_list if o == "false_alarm")
    return {"caught": (caught_of, caught_n), "false_alarms": (fa_of, fa_n)}
'''
new = '''    caught = outcomes_list.count("catch")
    defective = sum(1 for o in outcomes_list if o in ("catch", "miss", "wrong_reason"))
    alarms = outcomes_list.count("false_alarm")
    accepted = sum(1 for o in outcomes_list if o in ("agree", "false_alarm", "extra_catch"))
    return {"caught": (caught, defective), "false_alarms": (alarms, accepted)}
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_lr3b_frontier_id.py with exactly this:
```python
# FILE tests/aiplatform/test_lr3b_frontier_id.py
"""Tests for the id and the blank lines of a frontier review file."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr


@pytest.mark.parametrize("bad", [5, None, ["a"]])
def test_an_id_that_is_not_text_is_refused(bad: object) -> None:
    """A number, null or a list as id is a bad id and gives no record."""
    line = json.dumps({"id": bad, "verdict": "fix"})
    assert lr.frontier_records(line) == ({}, ["line 1: bad id"])


def test_a_line_without_an_id_is_refused() -> None:
    """A line without an id is a bad id."""
    assert lr.frontier_records('{"verdict": "fix"}') == ({}, ["line 1: bad id"])


@pytest.mark.parametrize("blank", ["   ", "\r", "\t"])
def test_a_line_of_spaces_is_blank(blank: str) -> None:
    """A line of only white space is skipped, and still counted."""
    assert lr.frontier_records(blank) == ({}, [])
    assert lr.frontier_records(blank + "\n\nnot json") == ({}, ["line 3: not JSON"])


def test_rates_count_out_of_total() -> None:
    """Each rate is the count first and the total second."""
    outcomes = ["catch", "miss", "miss", "false_alarm", "agree", "agree", "agree", "no_local"]
    assert lr.rates(outcomes) == {"caught": (1, 3), "false_alarms": (1, 4)}
```
Leave out the `# FILE` line.

## Read only these
- `sed -n '/^    lines = text.split/,/^    return records, problems/p' scripts/local-coder/local_review.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
