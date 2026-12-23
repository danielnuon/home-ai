---
id: rw4-window-phases
kind: feature
risk: R2
priority: 1
steps: 50
minutes: 45
data_class: public
depends_on: [rw4a-window-times]
allowed_paths:
  - scripts/local-coder/review_window.py
  - tests/aiplatform/test_rw4_window_phases.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw4_window_phases.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/review_window.py tests/aiplatform/test_rw4_window_phases.py
  - ruff format --check scripts/local-coder/review_window.py tests/aiplatform/test_rw4_window_phases.py
  - mypy --follow-imports=silent scripts/local-coder/review_window.py
---
# Review window: the next phase

## Goal
In scripts/local-coder/review_window.py write the body of `next_phase`, the last one missing. Its docstring is the contract: keep it. Then delete `_not_written` and the `NoReturn` import.

ruff allows 6 `return` statements in a function, so write it like this:
1. `if phase not in PHASES: raise ValueError(f"unknown phase {phase!r}")`.
2. `if facts.update and phase in ("code", "closing"): return "restart"`.
3. `tonight = night(facts.now, settings)`.
4. One private helper per phase with more than one rule: `_after_code`, `_after_closing`, `_after_review`. Each takes `(facts, tonight)` and returns a phase. For `opening` and `leaving` a conditional expression is enough. `restart` stays.
5. Return the result for `phase` from a chain of `if` statements or a dict. Only the helper of the current phase needs to run, but running them all does no harm.

## Tests
Create tests/aiplatform/test_rw4_window_phases.py. Start it with a module docstring, then exactly this:
```python
import datetime
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import review_window as rw
```
Give every test a one-line docstring.
Then add this as it is. Do not change it: if it fails, the body is wrong.
```python
INSIDE = datetime.datetime(2026, 1, 5, 2, 0)
OUTSIDE = datetime.datetime(2026, 1, 5, 12, 0)
ON = rw.Settings(enabled=True, start_hour=1, hours=4)


def facts(**changes: object) -> rw.Facts:
    """Facts inside the window with nothing going on, with changes."""
    base: dict[str, object] = {
        "now": INSIDE,
        "update": False,
        "running": 0,
        "window_open": False,
        "waiting": False,
        "last_night": "",
    }
    return rw.Facts(**(base | changes))  # type: ignore[arg-type]


@pytest.mark.parametrize("update", [True, False])
@pytest.mark.parametrize("waiting", [True, False])
@pytest.mark.parametrize("start", rw.PHASES)
def test_no_phase_gets_stuck(start: str, waiting: bool, update: bool) -> None:
    """After the window's end, every phase reaches code or restart within eight steps."""
    phase, window_open = start, True
    for _ in range(8):
        if phase == "leaving":
            window_open = False  # the queue asked the worker to swap back
        now = facts(now=OUTSIDE, update=update, waiting=waiting, window_open=window_open)
        phase = rw.next_phase(phase, now, ON)
    assert phase == ("restart" if update or start == "restart" else "code")
```
Below it, one parametrized test `test_rules` over `(phase, changes, expected)`, which calls `rw.next_phase(phase, facts(**changes), ON)`. The rows, with `changes` as a dict:
- `code`: `update` gives restart; `window_open` gives review; `waiting` gives closing; `waiting` with `last_night` "2026-01-05" stays; `waiting` with `last_night` "2026-01-04" gives closing; `waiting` with `now` OUTSIDE stays; nothing stays.
- `closing`: `update` gives restart; `waiting` with `now` OUTSIDE gives code; nothing waiting gives code; `waiting` with `running` 1 stays; `waiting` gives opening.
- `opening`: `window_open` gives review; nothing gives code.
- `review`: nothing gives code; `window_open` with `update` and `waiting` gives leaving; `window_open`, `waiting` and `now` OUTSIDE gives leaving; `window_open` gives leaving; `window_open` with `running` 1 stays; `window_open` with `waiting` stays.
- `leaving`: nothing gives code; `running` 1 stays; `window_open` stays.
- `restart`: nothing stays; `waiting` with `window_open` stays.
Last, a test that phase "other" raises `ValueError`.

## Read only these
- `sed -n '/^import /,/^def _not_written/p' scripts/local-coder/review_window.py`
- `sed -n '/^class Facts/,/^def parse_settings/p' scripts/local-coder/review_window.py`
- `sed -n '/^def next_phase/,/^def may_start/p' scripts/local-coder/review_window.py`

## Boundaries
Only the listed paths. Never edit or read tests/aiplatform/test_factory_contracts.py: it only checks that you left the docstrings, signatures and UPPERCASE constants alone. Make small edits; do not write review_window.py out again. No network, no new packages, only made-up values.

## Done when
All checks pass.
