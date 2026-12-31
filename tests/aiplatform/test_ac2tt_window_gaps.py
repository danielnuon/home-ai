"""Tests for slot_windows.busy_window covering gap and validation edge cases."""

import importlib
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

_path = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_path))
slot_windows = importlib.import_module("slot_windows")
busy_window = slot_windows.busy_window

BASE = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)
WINDOW = 180  # seconds


def _row(time_str: str, running: int) -> dict[str, object]:
    return {"time": time_str, "running": running}


def _make_samples(base: datetime, offsets: list[float], running: int) -> list[dict[str, object]]:
    return [_row((base + timedelta(seconds=o)).isoformat(), running) for o in offsets]


# --- 90-second gaps (boundary acceptance) ---


def test_gap_90_at_first_edge() -> None:
    """Assert True for a gap of exactly 90s at the first edge."""
    samples = _make_samples(BASE + timedelta(seconds=90), [0, 5], 1)
    it = iter(samples)
    result = busy_window(it, BASE, BASE + timedelta(seconds=180), 1)
    assert result is True
    last_sample = datetime.fromisoformat(samples[-1]["time"])
    gap = (BASE + timedelta(seconds=180) - last_sample).total_seconds()
    assert gap == 85.0


def test_gap_90_between_samples() -> None:
    """Assert True for a gap of exactly 90s between samples."""
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 90, 120], 1)
    it = iter(samples)
    result = busy_window(it, BASE, BASE + timedelta(seconds=180), 1)
    assert result is True
    last_sample = datetime.fromisoformat(samples[-1]["time"])
    gap = (BASE + timedelta(seconds=180) - last_sample).total_seconds()
    assert gap == 30.0


def test_gap_90_at_last_edge() -> None:
    """Assert True for a gap of exactly 90s at the last edge."""
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 60], 1)
    it = iter(samples)
    result = busy_window(it, BASE, BASE + timedelta(seconds=180), 1)
    assert result is True
    last_sample = datetime.fromisoformat(samples[-1]["time"])
    gap = (BASE + timedelta(seconds=180) - last_sample).total_seconds()
    assert gap == 90.0


# --- 91-second gaps (rejection) ---


def test_gap_91_internal() -> None:
    """Assert False for an internal 91s gap with both end gaps short."""
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 91, 120], 1)
    it = iter(samples)
    result = busy_window(it, BASE, BASE + timedelta(seconds=210), 1)
    assert result is False
    last_sample = datetime.fromisoformat(samples[-1]["time"])
    gap = (BASE + timedelta(seconds=210) - last_sample).total_seconds()
    assert gap == 60.0


def test_gap_91_tail() -> None:
    """Assert False for a 91s tail with all previous gaps short."""
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 60], 1)
    it = iter(samples)
    result = busy_window(it, BASE, BASE + timedelta(seconds=181), 1)
    assert result is False
    last_sample = datetime.fromisoformat(samples[-1]["time"])
    gap = (BASE + timedelta(seconds=181) - last_sample).total_seconds()
    assert gap == 91.0


def test_gap_half_second_tail() -> None:
    """Assert True at a tail of half a second."""
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 60], 1)
    it = iter(samples)
    result = busy_window(it, BASE, BASE + timedelta(seconds=90.5), 1)
    assert result is True
    last_sample = datetime.fromisoformat(samples[-1]["time"])
    gap = (BASE + timedelta(seconds=90.5) - last_sample).total_seconds()
    assert gap == 0.5


# --- 90.000001-second last gap (rejection) ---


def test_gap_90_000001_last() -> None:
    """Assert False for a last gap of 90.000001s."""
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 60], 1)
    it = iter(samples)
    result = busy_window(it, BASE, BASE + timedelta(seconds=180.000001), 1)
    assert result is False
    last_sample = datetime.fromisoformat(samples[-1]["time"])
    gap = (BASE + timedelta(seconds=180.000001) - last_sample).total_seconds()
    assert gap == 90.000001


# --- 91-second first gap followed by short remaining gaps ---


def test_gap_91_first_then_short() -> None:
    """Assert False for a 91s first gap with short remaining gaps."""
    samples = _make_samples(BASE + timedelta(seconds=91), [0, 5], 1)
    it = iter(samples)
    result = busy_window(it, BASE, BASE + timedelta(seconds=180), 1)
    assert result is False
    last_sample = datetime.fromisoformat(samples[-1]["time"])
    gap = (BASE + timedelta(seconds=180) - last_sample).total_seconds()
    assert gap == 84.0


# --- Invalid first two timestamps ---


def test_duplicated_first_two_timestamps() -> None:
    """Reject duplicated first two timestamps."""
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 0, 60], 1)
    assert busy_window(samples, BASE, BASE + timedelta(seconds=180), 1) is False


def test_backward_first_two_timestamps() -> None:
    """Reject backward first two timestamps."""
    samples = _make_samples(BASE + timedelta(seconds=30), [0, -10, 60], 1)
    assert busy_window(samples, BASE, BASE + timedelta(seconds=180), 1) is False


# --- Invalid running values ---


def test_float_running_one() -> None:
    """Reject float running=1.0."""
    samples = [
        _row((BASE + timedelta(seconds=30)).isoformat(), 1.0),
        _row((BASE + timedelta(seconds=60)).isoformat(), 1.0),
    ]
    assert busy_window(samples, BASE, BASE + timedelta(seconds=120), 1) is False


def test_running_below_n() -> None:
    """Reject samples with running below n."""
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 60], 0)
    assert busy_window(samples, BASE, BASE + timedelta(seconds=120), 1) is False


# --- n=1 valid ---


def test_n_one() -> None:
    """Assert True for n=1 with valid samples."""
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 60], 1)
    assert busy_window(samples, BASE, BASE + timedelta(seconds=120), 1) is True


# --- Out-of-window and running mismatch ---


def test_out_of_window_timestamp() -> None:
    """Reject an out-of-window timestamp."""
    samples = [
        _row((BASE - timedelta(seconds=1)).isoformat(), 1),
        _row((BASE + timedelta(seconds=30)).isoformat(), 1),
    ]
    assert busy_window(samples, BASE, BASE + timedelta(seconds=120), 1) is False


# --- Malformed n values ---


def test_n_true() -> None:
    """Reject malformed n=True."""
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 60], 1)
    assert busy_window(samples, BASE, BASE + timedelta(seconds=120), True) is False


def test_n_one_float() -> None:
    """Reject malformed n=1.0."""
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 60], 1)
    assert busy_window(samples, BASE, BASE + timedelta(seconds=120), 1.0) is False


def test_n_nine() -> None:
    """Reject n=9 with both reported running=9."""
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 60], 9)
    assert busy_window(samples, BASE, BASE + timedelta(seconds=120), 9) is False


# --- Bad date argument types ---


def test_bad_start_type() -> None:
    """Reject bad start argument type."""
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 60], 1)
    assert busy_window(samples, "not a datetime", BASE + timedelta(seconds=120), 1) is False


def test_bad_end_type() -> None:
    """Reject bad end argument type."""
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 60], 1)
    assert busy_window(samples, BASE, "not a datetime", 1) is False


# --- Naive timestamps ---


def test_naive_start() -> None:
    """Reject naive start timestamp."""
    naive_start = datetime(2026, 1, 1, 0, 0, 0)
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 60], 1)
    assert busy_window(samples, naive_start, BASE + timedelta(seconds=120), 1) is False


def test_naive_end() -> None:
    """Reject naive end timestamp."""
    naive_end = datetime(2026, 1, 1, 0, 2, 0)
    samples = _make_samples(BASE + timedelta(seconds=30), [0, 60], 1)
    assert busy_window(samples, BASE, naive_end, 1) is False


def test_naive_sample_time() -> None:
    """Reject sample with naive timestamp."""
    samples = [
        {"time": (BASE + timedelta(seconds=30)).isoformat().replace("+00:00", ""), "running": 1},
        _row((BASE + timedelta(seconds=60)).isoformat(), 1),
    ]
    assert busy_window(samples, BASE, BASE + timedelta(seconds=120), 1) is False


# --- Overflowing UTC conversion ---


def test_overflow_utc_in_bounds() -> None:
    """Reject overflowing UTC conversion in bounds."""
    far_future = datetime(9999, 12, 31, 23, 59, 59, tzinfo=UTC)
    samples = [
        _row(far_future.isoformat(), 1),
    ]
    # Need at least 2 samples; use a timezone that overflows when converting to UTC
    overflow_time = "2026-01-01T00:01:00+9999:00"
    samples = [
        _row(overflow_time, 1),
        _row(far_future.isoformat(), 1),
    ]
    assert busy_window(samples, BASE, BASE + timedelta(seconds=120), 1) is False
