---
id: lr10-review-time
kind: feature
risk: R2
priority: 3
steps: 30
minutes: 25
data_class: public
depends_on: [lr9-review-mix]
allowed_paths:
  - scripts/local-coder/review_job.py
  - scripts/local-coder/review_window.py
  - tests/aiplatform/test_lr10_review_time.py
  - tests/aiplatform/test_factory_contracts.py
  - tests/aiplatform/test_factory_review_spec.py
  - tests/aiplatform/test_rw4a_window_times.py
  - tests/aiplatform/test_rw6a_window_steps.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr10_review_time.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_lr8_verdict_first.py tests/aiplatform/test_factory_review_spec.py tests/aiplatform/test_rw4a_window_times.py tests/aiplatform/test_rw6a_window_steps.py
  - ruff check scripts/local-coder/review_job.py scripts/local-coder/review_window.py tests/aiplatform/test_lr10_review_time.py tests/aiplatform/test_factory_contracts.py
  - ruff format --check scripts/local-coder/review_job.py scripts/local-coder/review_window.py tests/aiplatform/test_lr10_review_time.py tests/aiplatform/test_factory_contracts.py
  - mypy --follow-imports=silent scripts/local-coder/review_job.py scripts/local-coder/review_window.py
---
# Local reviews get enough time to finish

## Goal
In five review nights one review in five gave no usable answer, nearly always because it ran out of steps or minutes before it wrote its file. A review gets 60 steps and 45 minutes instead of 40 and 30. The worker keeps the reviewer model 45 minutes past the window instead of 30, so a review that starts at the last moment can still finish. The first script changes the numbers. The second updates the two pins that cover them, and the third the numbers three older tests expect; the change to those contracts is intended. Run all three:
```python
from pathlib import Path

edits = {
    "scripts/local-coder/review_job.py": [
        ("REVIEW_STEPS = 40\nREVIEW_MINUTES = 30\n", "REVIEW_STEPS = 60\nREVIEW_MINUTES = 45\n"),
        ("``priority: 20``, ``steps: 40``,", "``priority: 20``, ``steps: 60``,"),
        ("``minutes: 30``, ``data_class: public``", "``minutes: 45``, ``data_class: public``"),
    ],
    "scripts/local-coder/review_window.py": [("GRACE_MINUTES = 30\n", "GRACE_MINUTES = 45\n")],
}
for name, pairs in edits.items():
    path = Path(name)
    text = path.read_text()
    for old, new in pairs:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    path.write_text(text)
```

```python
from pathlib import Path

path = Path("tests/aiplatform/test_factory_contracts.py")
text = path.read_text()
for old, new in [
    ('"review_job": "3ab6f2d93fe209fe"', '"review_job": "b243e0eecbb1307f"'),
    ('"review_window": "ae6e09bd370e0472"', '"review_window": "6680962d2e702cf0"'),
]:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
path.write_text(text)
```

```python
from pathlib import Path

edits = {
    "test_factory_review_spec": [
        ('["minutes"] == "30"', '["minutes"] == "45"', 1),
        ('["steps"] == "40"', '["steps"] == "60"', 1),
    ],
    "test_rw4a_window_times": [
        ("23), 270)", "23), 285)", 1),
        (", 90),", ", 105),", 2),
        ("30), 31)", "30), 46)", 1),
    ],
    "test_rw6a_window_steps": [("210", "225", 8)],
}
for name, changes in edits.items():
    path = Path(f"tests/aiplatform/{name}.py")
    text = path.read_text()
    for old, new, times in changes:
        assert text.count(old) == times, old
        text = text.replace(old, new)
    path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_lr10_review_time.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_lr10_review_time.py
"""Tests that a local review has the time it needs (lr10)."""

import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import review_job
import review_window


def test_a_review_gets_sixty_steps_and_forty_five_minutes() -> None:
    """The queue reads the limits from the front matter, the reviewer from the text."""
    text = review_job.review_spec("abc", "a" * 40, "T", "body", "ok")
    front, body = text.split("---\n")[1], text.split("---\n", 2)[2]
    assert "\nsteps: 60\nminutes: 45\n" in front
    assert "You have 60 steps and 45 minutes" in body


def test_a_review_started_at_the_last_moment_can_finish() -> None:
    """The worker keeps the reviewer model for a whole review after the window's end."""
    settings = review_window.Settings(enabled=True, start_hour=1, hours=4)
    last = datetime.datetime(2026, 1, 2, 4, 59)
    assert review_window.ask_minutes(last, settings) >= 1 + review_job.REVIEW_MINUTES


def test_the_longest_window_stays_inside_the_workers_limit() -> None:
    """The worker refuses a window of more than 360 minutes."""
    settings = review_window.Settings(enabled=True, start_hour=1, hours=review_window.MAX_HOURS)
    first = datetime.datetime(2026, 1, 2, 1, 0)
    assert review_window.ask_minutes(first, settings) <= 360
```

## Read only these
- `sed -n '20,35p' scripts/local-coder/review_job.py`

## Boundaries
Only the listed paths. These files are protected: an independent reviewer reads every line. In tests/aiplatform/test_factory_contracts.py change only the two pins the script changes, in the three older tests only the numbers, and never change any other docstring, signature or UPPERCASE constant they cover. No network, no new packages, only made-up values.

## Done when
All checks pass.
