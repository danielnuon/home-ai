---
id: q1-quiet-props
kind: test
priority: 47
allowed_paths:
  - tests/aiplatform/test_approval_gate_quiet_props.py
checks:
  - python -m pytest -q tests/aiplatform/test_approval_gate_quiet_props.py
  - ruff check tests/aiplatform/test_approval_gate_quiet_props.py
  - ruff format --check tests/aiplatform/test_approval_gate_quiet_props.py
---
# Property tests for quiet hours

## Goal
Hypothesis tests for `parse_window` and `held_until` in `src/aiplatform/approval_gate/quiet.py`
(spec 11.8, decision 246), in a new file `tests/aiplatform/test_approval_gate_quiet_props.py`.
Tests only: change no source file.

## How to work
- Read only: `cat src/aiplatform/approval_gate/quiet.py` (about 70 lines). Do not read other
  files.
- Use `from hypothesis import given, settings, strategies as st`; `@settings(max_examples=300)`.
- Always pass `tz=UTC` (`from datetime import UTC`) to `held_until`, never None.
- Times: `st.integers(min_value=1_700_000_000, max_value=1_900_000_000)` as epoch seconds.
- Windows: build `f"{h1:02d}:{m1:02d}–{h2:02d}:{m2:02d}"` from `st.integers(0, 23)` and
  `st.integers(0, 59)` (the dash is an en dash, U+2013).
- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 8):
1. `parse_window` of any `st.text()` returns None or a pair of `datetime.time`, never raises.
2. For any generated window with start != end, `parse_window` returns those two times; with
   start == end it returns None.
3. For any time and window, `held_until(now, w, UTC)` is None or satisfies
   `now < result <= now + 24 * 3600`.
4. When `held_until` returns `r`, then `held_until(r, w, UTC)` is None (the end is outside).
5. When `held_until` returns `r`, the UTC wall clock of `r` equals the window's end time
   (hours and minutes, seconds 0).
6. When `held_until(now, w, UTC)` is None and the window is non-empty, the UTC wall-clock time of
   `now` is not inside the window (oracle written independently: for start < end,
   inside = start <= t < end; for start > end, inside = t >= start or t < end).
7. A plain hyphen gives the same result as the en dash for the same window.
8. Any `st.text()` window value: `held_until` returns None or a float, never raises.

## Do not
Change any source file.

## Done when
Every command under `checks` passes.
