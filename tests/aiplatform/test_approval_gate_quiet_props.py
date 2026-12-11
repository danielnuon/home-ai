"""Hypothesis property tests for parse_window and held_until in quiet.py."""

from datetime import UTC, datetime, time

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.approval_gate.quiet import held_until, parse_window

# Time strategies
_times = st.integers(min_value=0, max_value=23)
_minutes = st.integers(min_value=0, max_value=59)
_epochs = st.integers(min_value=1_700_000_000, max_value=1_900_000_000)


# Build a window string from start/end components
def _make_window(h1: int, m1: int, h2: int, m2: int) -> str:
    """A window string with an en dash."""
    return f"{h1:02d}:{m1:02d}\u2013{h2:02d}:{m2:02d}"


_windows = st.builds(_make_window, _times, _minutes, _times, _minutes)
"""Well-formed windows, so the held_until properties are not vacuous (review fix)."""


@settings(max_examples=300)
@given(st.text())
def test_parse_window_any_text_returns_none_or_pair(value):
    """parse_window of any st.text() returns None or a pair of datetime.time, never raises."""
    result = parse_window(value)
    if result is None:
        return
    assert isinstance(result, tuple)
    assert len(result) == 2
    assert isinstance(result[0], time)
    assert isinstance(result[1], time)


@settings(max_examples=300)
@given(_times, _minutes, _times, _minutes)
def test_parse_window_generated_window_returns_times(h1, m1, h2, m2):
    """For any generated window with start != end, parse_window returns those two times."""
    window = _make_window(h1, m1, h2, m2)
    result = parse_window(window)
    if h1 == h2 and m1 == m2:
        assert result is None
    else:
        assert result is not None
        start, end = result
        assert start == time(h1, m1)
        assert end == time(h2, m2)


@settings(max_examples=300)
@given(_epochs, _windows)
def test_held_until_result_in_range(now, value):
    """held_until(now, w, UTC) is None or satisfies now < result <= now + 24*3600."""
    result = held_until(now, value, UTC)
    if result is None:
        return
    assert isinstance(result, float)
    assert now < result <= now + 24 * 3600


@settings(max_examples=300)
@given(_epochs, _windows)
def test_held_until_twice_returns_none(now, value):
    """When held_until returns r, then held_until(r, w, UTC) is None."""
    result = held_until(now, value, UTC)
    if result is None:
        return
    second = held_until(result, value, UTC)
    assert second is None


@settings(max_examples=300)
@given(_epochs, _windows)
def test_held_until_result_has_window_end_time(now, value):
    """When held_until returns r, the UTC wall clock of r equals the window's end time."""
    result = held_until(now, value, UTC)
    if result is None:
        return
    window = parse_window(value)
    if window is None:
        return
    _, end = window
    dt = datetime.fromtimestamp(result, UTC)
    assert dt.hour == end.hour
    assert dt.minute == end.minute
    assert dt.second == 0


@settings(max_examples=300)
@given(_epochs, _times, _minutes, _times, _minutes)
def test_held_until_none_means_not_inside(now, h1, m1, h2, m2):
    """When held_until is None and window is non-empty, now is not inside the window."""
    window = _make_window(h1, m1, h2, m2)
    parsed = parse_window(window)
    if parsed is None:
        return
    result = held_until(now, window, UTC)
    local = datetime.fromtimestamp(now, UTC)
    clock = local.time()
    start, end = parsed
    crosses = start > end
    inside = (clock >= start or clock < end) if crosses else start <= clock < end
    assert (result is not None) == inside  # review fix: the oracle both ways


@settings(max_examples=300)
@given(_epochs, _times, _minutes, _times, _minutes)
def test_hyphen_same_as_en_dash(now, h1, m1, h2, m2):
    """A plain hyphen gives the same result as the en dash for the same window."""
    en_dash_window = _make_window(h1, m1, h2, m2)
    hyphen_window = f"{h1:02d}:{m1:02d}-{h2:02d}:{m2:02d}"
    r1 = held_until(now, en_dash_window, UTC)
    r2 = held_until(now, hyphen_window, UTC)
    assert r1 == r2


@settings(max_examples=300)
@given(_epochs, st.text())
def test_held_until_any_text_returns_none_or_float(now, value):
    """Any st.text() window value: held_until returns None or a float, never raises."""
    result = held_until(now, value, UTC)
    if result is None:
        return
    assert isinstance(result, float)
