---
id: rw4a-window-times
kind: feature
risk: R2
priority: 1
steps: 30
minutes: 25
data_class: public
depends_on: [rw4b-window-settings]
allowed_paths:
  - scripts/local-coder/review_window.py
  - tests/aiplatform/test_rw4a_window_times.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw4a_window_times.py tests/aiplatform/test_rw4b_window_settings.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/review_window.py tests/aiplatform/test_rw4a_window_times.py
  - ruff format --check scripts/local-coder/review_window.py tests/aiplatform/test_rw4a_window_times.py
  - mypy --follow-imports=silent scripts/local-coder/review_window.py
---
# Review window: its times

## Goal
Write the bodies of `night`, `ask_minutes` and `may_start` in scripts/local-coder/review_window.py. Their docstrings are the contract. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/review_window.py")
text = path.read_text()
old = '''def night(now: datetime.datetime, settings: Settings) -> str:
'''
new = '''def _start(now: datetime.datetime, settings: Settings) -> datetime.datetime | None:
    """The start of the window ``now`` is in, or None."""
    if not settings.enabled:
        return None
    for day in (now.date(), now.date() - datetime.timedelta(days=1)):
        start = datetime.datetime.combine(day, datetime.time(settings.start_hour))
        if start <= now < start + datetime.timedelta(hours=settings.hours):
            return start
    return None


def night(now: datetime.datetime, settings: Settings) -> str:
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''        The date, or ``""``.
    """
    _ = (now, settings)
    _not_written("rw4-window-phases")
'''
new = '''        The date, or ``""``.
    """
    start = _start(now, settings)
    return start.date().isoformat() if start else ""
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''    _ = (phase, job)
    _not_written("rw4-window-phases")
'''
new = '''    if phase == "review":
        return job == "review"
    return phase == "code" and job != "review"
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''0 outside the window.
    """
    _ = (now, settings)
    _not_written("rw4-window-phases")
'''
new = '''0 outside the window.
    """
    start = _start(now, settings)
    if start is None:
        return 0
    left = start + datetime.timedelta(hours=settings.hours) - now
    return math.ceil(left.total_seconds() / 60) + GRACE_MINUTES
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = '''import json
'''
new = '''import json
import math
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

Leave `next_phase`, `_not_written` and the `NoReturn` import alone: the next task needs them.

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_rw4a_window_times.py with exactly this:
```python
# FILE tests/aiplatform/test_rw4a_window_times.py
"""Tests for when the review window is open."""

import datetime
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import review_window as rw

WINDOW = rw.Settings(enabled=True, start_hour=23, hours=4)
OFF = rw.Settings(enabled=False, start_hour=23, hours=4)


def _at(day: int, hour: int, minute: int = 0, second: int = 0) -> datetime.datetime:
    """A made-up time in January 2027."""
    return datetime.datetime(2027, 1, day, hour, minute, second)


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (_at(5, 22, 59, 59), ""),
        (_at(5, 23), "2027-01-05"),
        (_at(6, 0), "2027-01-05"),
        (_at(6, 2, 59, 59), "2027-01-05"),
        (_at(6, 3), ""),
        (_at(6, 23), "2027-01-06"),
    ],
)
def test_night_keeps_the_date_it_started_on(now: datetime.datetime, expected: str) -> None:
    """The night is the date the window started, and empty outside it or when it is off."""
    assert rw.night(now, WINDOW) == expected
    assert rw.night(now, OFF) == ""


@pytest.mark.parametrize(
    ("now", "minutes"),
    [
        (_at(5, 23), 270),
        (_at(6, 2), 90),
        (_at(6, 2, 0, 30), 90),
        (_at(6, 2, 59, 30), 31),
        (_at(5, 22), 0),
        (_at(6, 3), 0),
    ],
)
def test_ask_minutes_rounds_up_and_adds_the_grace(now: datetime.datetime, minutes: int) -> None:
    """The rest of the window in whole minutes plus the grace, and 0 outside it."""
    assert rw.ask_minutes(now, WINDOW) == minutes
    assert rw.ask_minutes(now, OFF) == 0


@pytest.mark.parametrize("phase", rw.PHASES)
@pytest.mark.parametrize("job", ["code", "review", "draft", None])
def test_may_start(phase: str, job: str | None) -> None:
    """Reviews start only in ``review``, everything else only in ``code``."""
    expected = {"code": job != "review", "review": job == "review"}.get(phase, False)
    assert rw.may_start(phase, job) is expected
```
Leave out the `# FILE` line.

## Read only these
- `sed -n '/^def night/,/^def next_phase/p;/^def may_start/,$p' scripts/local-coder/review_window.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
