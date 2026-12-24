---
id: rw4c-day-closing
kind: feature
risk: R2
priority: 0
steps: 25
minutes: 20
data_class: public
depends_on: [rw4-window-phases]
allowed_paths:
  - scripts/local-coder/review_window.py
  - tests/aiplatform/test_rw4_window_phases.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw4_window_phases.py tests/aiplatform/test_factory_contracts.py
  - sh -c "ruff check scripts/local-coder/review_window.py tests/aiplatform/test_rw4_window_phases.py"
  - sh -c "ruff format --check scripts/local-coder/review_window.py tests/aiplatform/test_rw4_window_phases.py"
  - sh -c "mypy --follow-imports=silent scripts/local-coder/review_window.py"
---
# Review window: do not close during the day

## Goal
`next_phase` must start a window only inside the window's hours. Outside them `tonight` is empty, and an empty text differs from last night's date. So from the second day on, with a review waiting, the queue would stop its coding tasks all day long. Fix the rule and add the missing test rows. This file is protected: an independent reviewer reads every line. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/review_window.py")
text = path.read_text()
old = """    if facts.waiting and tonight != facts.last_night:
"""
new = """    if facts.waiting and tonight not in ("", facts.last_night):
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

Add the rows for the day with this script:
```python
from pathlib import Path

path = Path("tests/aiplatform/test_rw4_window_phases.py")
text = path.read_text()
old = """        ("code", {"now": OUTSIDE}, "code"),
"""
new = """        ("code", {"now": OUTSIDE}, "code"),
        ("code", {"now": OUTSIDE, "waiting": True}, "code"),
        ("code", {"now": OUTSIDE, "waiting": True, "last_night": "2026-01-04"}, "code"),
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## Read only these
- `sed -n '/^def _after_code/,/^def _after_closing/p' scripts/local-coder/review_window.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
