---
id: rw4b-window-settings
kind: feature
risk: R2
priority: 1
steps: 30
minutes: 25
data_class: public
allowed_paths:
  - scripts/local-coder/review_window.py
  - tests/aiplatform/test_rw4b_window_settings.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw4b_window_settings.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/review_window.py tests/aiplatform/test_rw4b_window_settings.py
  - ruff format --check scripts/local-coder/review_window.py tests/aiplatform/test_rw4b_window_settings.py
  - mypy --follow-imports=silent scripts/local-coder/review_window.py
---
# Review window: read its settings

## Goal
Write the body of `parse_settings` in scripts/local-coder/review_window.py. Its docstring is the contract. `type(x) is int` is needed because `True` is an `int` in Python. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/review_window.py")
text = path.read_text()
old = """    _ = text
    _not_written("rw4-window-phases")
"""
new = """    try:
        raw = json.loads(text)
    except (ValueError, RecursionError):
        return Settings()
    if not isinstance(raw, dict) or set(raw) != {"enabled", "start_hour", "hours"}:
        return Settings()
    enabled, start, hours = raw["enabled"], raw["start_hour"], raw["hours"]
    typed = type(enabled) is bool and type(start) is int and type(hours) is int
    if not typed or not 0 <= start <= 23 or not 1 <= hours <= MAX_HOURS:
        return Settings()
    return Settings(enabled, start, hours)
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """import datetime
"""
new = """import datetime
import json
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

Leave the other functions, `_not_written` and the `NoReturn` import alone.

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_rw4b_window_settings.py with exactly this:
```python
# FILE tests/aiplatform/test_rw4b_window_settings.py
"""Tests for the review window's settings file."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import review_window as rw

GOOD: dict[str, object] = {"enabled": True, "start_hour": 23, "hours": 4}


def test_good_settings_are_read() -> None:
    """Every value of a good file is used, up to both ends of each range."""
    assert rw.parse_settings(json.dumps(GOOD)) == rw.Settings(True, 23, 4)
    low = json.dumps({"enabled": False, "start_hour": 0, "hours": 1})
    assert rw.parse_settings(low) == rw.Settings(False, 0, 1)
    assert rw.parse_settings(json.dumps({**GOOD, "hours": 5})) == rw.Settings(True, 23, 5)


@pytest.mark.parametrize(
    "change",
    [
        {"extra": 1},
        {"enabled": 1},
        {"start_hour": True},
        {"start_hour": 24},
        {"start_hour": -1},
        {"hours": 0},
        {"hours": 6},
        {"hours": 4.0},
        {"hours": True},
        {"hours": "4"},
    ],
)
def test_a_wrong_value_turns_the_window_off(change: dict[str, object]) -> None:
    """One wrong value gives the default settings, which are off."""
    assert rw.parse_settings(json.dumps({**GOOD, **change})) == rw.Settings()


@pytest.mark.parametrize("key", ["enabled", "start_hour", "hours"])
def test_a_missing_key_turns_the_window_off(key: str) -> None:
    """A file without one of the keys gives the default settings."""
    text = json.dumps({k: v for k, v in GOOD.items() if k != key})
    assert rw.parse_settings(text) == rw.Settings()


@pytest.mark.parametrize("text", ["", "[]", "null", "{", "[" * 100_000])
def test_text_that_is_no_object_turns_the_window_off(text: str) -> None:
    """Text that is not a JSON object never raises."""
    assert rw.parse_settings(text) == rw.Settings()
```
Leave out the `# FILE` line.

## Read only these
- `sed -n '/^def parse_settings/,/^def night/p' scripts/local-coder/review_window.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
