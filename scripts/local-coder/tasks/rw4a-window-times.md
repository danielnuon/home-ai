---
id: rw4a-window-times
kind: feature
risk: R2
priority: 1
steps: 50
minutes: 45
data_class: public
allowed_paths:
  - scripts/local-coder/review_window.py
  - tests/aiplatform/test_rw4a_window_times.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw4a_window_times.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/review_window.py tests/aiplatform/test_rw4a_window_times.py
  - ruff format --check scripts/local-coder/review_window.py tests/aiplatform/test_rw4a_window_times.py
  - mypy --follow-imports=silent scripts/local-coder/review_window.py
---
# Review window: its settings and times

## Goal
In scripts/local-coder/review_window.py write the bodies of `parse_settings`, `night`, `ask_minutes` and `may_start`. Their docstrings are the contract: keep them. Replace each `_ = ...` and `_not_written(...)` pair with the body. Leave `next_phase`, `_not_written` and the `NoReturn` import alone: the next task needs them.

- `parse_settings`: catch `(ValueError, RecursionError)` from `json.loads`. Check whole numbers with `type(x) is int`, since `True` is an `int` in Python, and `enabled` with `type(x) is bool`.
- One private helper finds the start of the current window: `_start(now, settings) -> datetime.datetime | None`. None when not enabled. Try today's date, then yesterday's, with `datetime.datetime.combine(day, datetime.time(settings.start_hour))`; return the start for which `start <= now < start + datetime.timedelta(hours=settings.hours)`.
- `night`: that start's date in ISO form, or "".
- `ask_minutes`: `math.ceil` of the seconds from `now` to the window's end divided by 60, plus `GRACE_MINUTES`; 0 without a start.
- `may_start`: two comparisons.

## Tests
Create tests/aiplatform/test_rw4a_window_times.py. Start it with a module docstring, then exactly this:
```python
import datetime
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import review_window as rw
```
Give every test a one-line docstring.
- `parse_settings`: `{"enabled": true, "start_hour": 23, "hours": 4}` gives those settings. One parametrized test, each giving `rw.Settings()`: "", "[]", a missing key, an extra key, `enabled` 1, `start_hour` true, 24 and -1, `hours` 0, 6 and 4.0, and `"[" * 100_000`.
- `night` with start 23 and 4 hours, enabled: 22:59 gives "", 23:00 gives that date, 02:59 the next day gives the first date, 03:00 gives "". The same times with `enabled` false give "".
- `ask_minutes` in that window: 02:00 gives 90, 02:00:30 gives 90, 02:59:30 gives 31, 22:00 gives 0.
- `may_start`: for every phase in `rw.PHASES` and each of "code", "review", "draft" and None: True only for "review" in phase `review`, and for the other three in phase `code`.

## Read only these
- `sed -n '/^import datetime/,/^GRACE/p' scripts/local-coder/review_window.py`
- `sed -n '/^class Settings/,/^@dataclass/p;/^def parse_settings/,/^def next_phase/p' scripts/local-coder/review_window.py`
- `sed -n '/^def may_start/,$p' scripts/local-coder/review_window.py`

## Boundaries
Only the listed paths. Never edit or read tests/aiplatform/test_factory_contracts.py: it only checks that you left the docstrings, signatures and UPPERCASE constants alone. Make small edits; do not write review_window.py out again. No network, no new packages, only made-up values.

## Done when
All checks pass.
