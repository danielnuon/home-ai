---
id: lr3c-secret-tests
kind: tests
risk: R1
priority: 2
steps: 25
minutes: 20
data_class: public
depends_on: [lr3b-frontier-id]
allowed_paths:
  - tests/aiplatform/test_lr3_compare.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr3_compare.py
  - ruff check tests/aiplatform/test_lr3_compare.py
  - ruff format --check tests/aiplatform/test_lr3_compare.py
---
# Local reviewer: two tests that could not fail

## Goal
In tests/aiplatform/test_lr3_compare.py, `test_problem_text_never_contains_line_content` never puts its secret in a line, so it cannot fail, and `test_blank_lines_count_in_line_numbers` never looks at a line number. The file also holds a copy of `OUTCOMES` that nothing uses. Run this script:
```python
from pathlib import Path

path = Path("tests/aiplatform/test_lr3_compare.py")
text = path.read_text()
old = """    secret = "made-up-secret"
    for desc, line_content, _ in BAD_LINE_CASES:
        _records, problems = lr.frontier_records(line_content)
        for p in problems:
            assert secret not in p, f"Problem text for {desc} contains secret"
"""
new = """    secret = "Made-up-secret"
    lines = [secret, json.dumps([secret]), _make_record(**{secret: 1})]
    lines += [_make_record(**{key: secret}) for key in ("id", "verdict", "sha", "confirmed")]
    for line in lines:
        records, problems = lr.frontier_records(line)
        assert records == {}
        assert len(problems) == 1
        assert secret.lower() not in problems[0].lower()
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """OUTCOMES = (
    "agree",
    "catch",
    "miss",
    "wrong_reason",
    "false_alarm",
    "extra_catch",
    "to_confirm",
    "unreadable",
    "other_commit",
    "no_local",
)

"""
new = """"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        line = _make_record(id="a1", verdict="fix", confirmed=True)
        records, _problems = lr.frontier_records("\\n\\n" + line)
        assert "a1" in records
"""
new = """        assert lr.frontier_records("\\n\\nnot json") == ({}, ["line 3: not JSON"])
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
- `grep -n '^def test_\|^class \|    def test_' tests/aiplatform/test_lr3_compare.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
