"""Offline tests for busy_window in scripts/local-coder/slot_windows.py."""

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_windows = __import__("importlib").import_module("slot_windows")
busy_window = slot_windows.busy_window

BASE = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)


def _ts(dt: datetime) -> str:
    """Format datetime as ISO string."""
    return dt.isoformat()


def _samples(times: list[datetime], n: int) -> list[dict]:
    """Build sample list with running=n for each time."""
    return [{"time": _ts(t), "running": n} for t in times]


# ── Valid cases ──────────────────────────────────────────────────────


def test_two_samples_exact_endpoints() -> None:
    """Two samples within 90s gaps should pass."""
    start = BASE
    end = BASE + timedelta(seconds=181)
    s = _samples([start + timedelta(seconds=1), start + timedelta(seconds=91)], 3)
    assert busy_window(s, start, end, 3) is True


def test_three_samples_generator() -> None:
    """A generator yielding three valid records should pass."""
    start = BASE
    end = BASE + timedelta(seconds=150)

    def gen():
        for i in range(3):
            yield {"time": _ts(start + timedelta(seconds=30 * (i + 1))), "running": 5}

    assert busy_window(gen(), start, end, 5) is True


def test_n_equals_one() -> None:
    """n=1 should be accepted."""
    start = BASE
    end = BASE + timedelta(seconds=181)
    s = _samples([start + timedelta(seconds=1), start + timedelta(seconds=91)], 1)
    assert busy_window(s, start, end, 1) is True


def test_n_equals_eight() -> None:
    """n=8 should be accepted."""
    start = BASE
    end = BASE + timedelta(seconds=181)
    s = _samples([start + timedelta(seconds=1), start + timedelta(seconds=91)], 8)
    assert busy_window(s, start, end, 8) is True


def test_crossing_midnight() -> None:
    """Samples crossing midnight should work."""
    start = datetime(2026, 6, 15, 23, 59, 10, tzinfo=UTC)
    end = datetime(2026, 6, 16, 0, 1, 10, tzinfo=UTC)
    s = _samples([start + timedelta(seconds=1), start + timedelta(seconds=60)], 2)
    assert busy_window(s, start, end, 2) is True


# ── Gap boundary: exactly 90s ───────────────────────────────────────


def test_gap_start_first_exactly_90s() -> None:
    """Gap of exactly 90s from start to first sample should pass."""
    start = BASE
    end = BASE + timedelta(seconds=181)
    s = _samples([start + timedelta(seconds=90), start + timedelta(seconds=180)], 3)
    assert busy_window(s, start, end, 3) is True


def test_gap_adjacent_exactly_90s() -> None:
    """Gap of exactly 90s between adjacent samples should pass."""
    start = BASE
    end = BASE + timedelta(seconds=270)
    s = _samples([start + timedelta(seconds=90), start + timedelta(seconds=180)], 3)
    assert busy_window(s, start, end, 3) is True


def test_gap_last_end_exactly_90s() -> None:
    """Gap of exactly 90s from last sample to end should pass."""
    start = BASE
    end = BASE + timedelta(seconds=181)
    s = _samples([start + timedelta(seconds=1), start + timedelta(seconds=91)], 3)
    assert busy_window(s, start, end, 3) is True


# ── Gap boundary: just over 90s ─────────────────────────────────────


def test_gap_start_first_over_90s() -> None:
    """Gap just over 90s from start to first sample should fail."""
    start = BASE
    end = BASE + timedelta(seconds=182)
    s = _samples([start + timedelta(seconds=91), start + timedelta(seconds=92)], 3)
    assert busy_window(s, start, end, 3) is False


def test_gap_adjacent_over_90s() -> None:
    """Gap just over 90s between adjacent samples should fail."""
    start = BASE
    end = BASE + timedelta(seconds=272)
    s = _samples([start + timedelta(seconds=91), start + timedelta(seconds=182)], 3)
    assert busy_window(s, start, end, 3) is False


def test_gap_last_end_over_90s() -> None:
    """Gap just over 90s from last sample to end should fail."""
    start = BASE
    end = BASE + timedelta(seconds=182)
    s = _samples([start + timedelta(seconds=1), start + timedelta(seconds=90)], 3)
    assert busy_window(s, start, end, 3) is False


# ── Invalid arguments ───────────────────────────────────────────────


def test_n_zero() -> None:
    """n=0 should return False."""
    assert busy_window([], BASE, BASE + timedelta(seconds=60), 0) is False


def test_n_nine() -> None:
    """n=9 should return False."""
    assert busy_window([], BASE, BASE + timedelta(seconds=60), 9) is False


def test_n_negative() -> None:
    """n=-1 should return False."""
    assert busy_window([], BASE, BASE + timedelta(seconds=60), -1) is False


def test_n_float() -> None:
    """n=3.0 (float) should return False."""
    assert busy_window([], BASE, BASE + timedelta(seconds=60), 3.0) is False


def test_n_bool() -> None:
    """n=True (bool) should return False."""
    assert busy_window([], BASE, BASE + timedelta(seconds=60), True) is False


def test_start_not_datetime() -> None:
    """start as string should return False."""
    assert busy_window([], "2026-06-15T10:00:00+00:00", BASE, 3) is False


def test_end_not_datetime() -> None:
    """end as string should return False."""
    assert busy_window([], BASE, "2026-06-15T10:01:00+00:00", 3) is False


def test_start_naive() -> None:
    """start without tzinfo should return False."""
    naive = datetime(2026, 6, 15, 10, 0, 0)
    assert busy_window([], naive, BASE, 3) is False


def test_end_naive() -> None:
    """end without tzinfo should return False."""
    naive = datetime(2026, 6, 15, 10, 1, 0)
    assert busy_window([], BASE, naive, 3) is False


def test_start_gte_end() -> None:
    """start >= end should return False."""
    assert busy_window([], BASE, BASE, 3) is False
    assert busy_window([], BASE + timedelta(seconds=10), BASE, 3) is False


# ── Sample validation ───────────────────────────────────────────────


def test_one_sample_only() -> None:
    """Only one sample should return False."""
    s = _samples([BASE + timedelta(seconds=30)], 3)
    assert busy_window(s, BASE, BASE + timedelta(seconds=180), 3) is False


def test_out_of_sequence() -> None:
    """Out-of-order samples should return False."""
    times = [BASE + timedelta(seconds=60), BASE + timedelta(seconds=30)]
    s = _samples(times, 3)
    assert busy_window(s, BASE, BASE + timedelta(seconds=180), 3) is False


def test_duplicate_times() -> None:
    """Duplicate timestamps should return False."""
    t = BASE + timedelta(seconds=30)
    s = _samples([t, t], 3)
    assert busy_window(s, BASE, BASE + timedelta(seconds=180), 3) is False


def test_missing_running_field() -> None:
    """Row missing 'running' should return False."""
    s = [{"time": _ts(BASE + timedelta(seconds=1))}]
    assert busy_window(s, BASE, BASE + timedelta(seconds=180), 3) is False


def test_naive_time_string() -> None:
    """Row with naive datetime string should return False."""
    s = [{"time": "2026-06-15T10:00:01", "running": 3}]
    assert busy_window(s, BASE, BASE + timedelta(seconds=180), 3) is False


def test_invalid_time_string() -> None:
    """Row with malformed time string should return False."""
    s = [{"time": "not-a-date", "running": 3}]
    assert busy_window(s, BASE, BASE + timedelta(seconds=180), 3) is False


def test_running_is_bool() -> None:
    """Row with running=True should return False."""
    s = [{"time": _ts(BASE + timedelta(seconds=1)), "running": True}]
    assert busy_window(s, BASE, BASE + timedelta(seconds=180), 3) is False


def test_running_wrong_value() -> None:
    """Row with running != n should return False."""
    s = _samples([BASE + timedelta(seconds=1)], 3)
    s[0]["running"] = 5
    assert busy_window(s, BASE, BASE + timedelta(seconds=180), 3) is False


def test_underfull_samples() -> None:
    """Too few samples to cover the window should return False."""
    start = BASE
    end = BASE + timedelta(seconds=300)
    s = _samples([start + timedelta(seconds=1), end - timedelta(seconds=1)], 3)
    # Gap from first to last: 298s > 90s
    assert busy_window(s, start, end, 3) is False


def test_overfull_samples() -> None:
    """Sample outside [start, end) should return False."""
    s = _samples([BASE + timedelta(seconds=-1)], 3)
    assert busy_window(s, BASE, BASE + timedelta(seconds=180), 3) is False


def test_sample_after_end() -> None:
    """Sample at or after end should return False."""
    s = _samples([BASE + timedelta(seconds=180)], 3)
    assert busy_window(s, BASE, BASE + timedelta(seconds=180), 3) is False


def test_non_mapping_row() -> None:
    """Non-mapping row should return False."""
    s = [BASE + timedelta(seconds=1)]
    assert busy_window(s, BASE, BASE + timedelta(seconds=180), 3) is False
