---
id: r2a-thermal-ladder-tests
kind: tests
priority: 64
allowed_paths:
  - tests/aiplatform/test_operations_thermal.py
checks:
  - python -m pytest -q tests/aiplatform/test_operations_thermal.py
  - ruff check tests/aiplatform/test_operations_thermal.py
  - ruff format --check tests/aiplatform/test_operations_thermal.py
---
# Test the thermal ladder

## Goal
`ThermalLadder` in `src/aiplatform/operations/resources.py` (spec 8.11.4) applies thermal
steps with hold times. Test it in a new file `tests/aiplatform/test_operations_thermal.py`. Do
not change the module. (Split from r2, whose prompt outgrew the context.)

## How to work
- Read only lines 1-75 of `resources.py` (`sed -n '1,75p'`). Nothing else.
- Helper, verbatim:

```python
from datetime import UTC, datetime, timedelta

from aiplatform.operations.resources import ThermalLadder

T = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def feed(ladder: ThermalLadder, state: str, start: datetime, seconds: int) -> tuple[str, datetime]:
    """Feed ``state`` every 30 s from ``start`` for ``seconds``; return the step and next time."""
    step, now = ladder.step, start
    for i in range(seconds // 30 + 1):
        now = start + timedelta(seconds=30 * i)
        step = ladder.observe(state, now)
    return step, now + timedelta(seconds=30)
```
- Keep each test short; run only the new test file; never print whole files.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (6):
1. Fresh ladder is `"nominal"`; `feed(l, "fair", T, 600)` stays `"nominal"`.
2. `feed(l, "serious", T, 90)` gives `"nominal"`; continuing to 120 s from `T` gives `"serious"`.
3. `feed(l, "critical", T, 120)` gives `"critical"`.
4. From critical, `feed(..., "nominal", ..., 600)` gives `"serious"`, then 600 s more gives
   `"nominal"` (one step at a time; `CALM_HOLD` is 10 minutes).
5. `l.observe("hot", T)` returns the current step and changes nothing.
6. Four `serious` readings 30 s apart from `T` give `l.serious_minutes == {"2026-12-10": 2.0}`.

## Edge cases (spec 8.9.6 rule 2)
- `dates-and-times.md`: D12 (tests 2 and 4: just before and at each hold time).

## Do not
Change any file except the new test file.

## Done when
Every command under `checks` passes.
