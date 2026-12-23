---
id: rw4-window-phases
kind: feature
risk: R2
priority: 2
steps: 80
minutes: 60
data_class: public
allowed_paths:
  - scripts/local-coder/review_window.py
  - tests/aiplatform/test_rw4_window_phases.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw4_window_phases.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/review_window.py tests/aiplatform/test_rw4_window_phases.py
  - ruff format --check scripts/local-coder/review_window.py tests/aiplatform/test_rw4_window_phases.py
  - mypy --follow-imports=silent scripts/local-coder/review_window.py
---
# Review window: the phases of the queue

## Goal
Write the five bodies in scripts/local-coder/review_window.py (`parse_settings`, `night`, `next_phase`, `may_start`, `ask_minutes`). The docstrings are the contract: keep them. Replace each `_ = ...` and `_not_written(...)` pair, then delete `_not_written` and the `NoReturn` import.

- `parse_settings`: catch `(ValueError, RecursionError)` from `json.loads`. Check whole numbers with `type(x) is int`, since `True` is an `int` in Python.
- `night`: try today's date, then yesterday's, with `datetime.datetime.combine(day, datetime.time(settings.start_hour))`.
- `next_phase`: ruff allows 6 `return` statements. Handle an unknown phase and the `update` rule for `code` and `closing` first, then build a dict from phase to next phase and return one entry.
- `ask_minutes`: `math.ceil` of the seconds left divided by 60, plus `GRACE_MINUTES`.

## Tests
Create tests/aiplatform/test_rw4_window_phases.py. Import the module like this:
```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import review_window as rw  # noqa: E402
```
- `parse_settings`: a good text; and `Settings()` for an empty text, `[]`, a missing key, an extra key, `enabled` 1, `start_hour` true, 24 and -1, `hours` 0, 6 and 4.0.
- `night` with start 23 and 4 hours: 22:59 gives "", 23:00 gives that date, 02:59 the next day gives the first date, 03:00 gives "". Not enabled gives "".
- `next_phase`: one parametrized test with a row for every rule in the docstring, and for every phase a row where it stays.
- `code` with `last_night` equal to this night stays `code`; with another date it gives `closing`.
- No phase gets stuck: for every phase and every mix of `update` and `waiting`, with nothing running, outside the window, and `window_open` True until the phase `leaving` was seen, eight steps end in `restart` when `update` is true or the phase was `restart`, else in `code`.
- An unknown phase raises `ValueError`.
- `may_start`: every phase with "code", "review", "draft" and None.
- `ask_minutes`: 02:00 in a 23 to 03 window gives 90; 02:00:30 gives 90; outside gives 0.

## Read only these
- `cat scripts/local-coder/review_window.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
