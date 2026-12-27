"""Tests for UTC-aware clock edge cases in slot_windows.busy_window."""

import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_windows = __import__("importlib").import_module("slot_windows")
busy_window = slot_windows.busy_window

from zoneinfo import ZoneInfo


def _ts(dt: datetime) -> str:
    """Format datetime as ISO string."""
    return dt.isoformat()


def _samples(times: list[datetime], n: int) -> list[dict[str, object]]:
    """Build sample list with running=n for each time."""
    return [{"time": _ts(t), "running": n} for t in times]


def test_malformed_timestamp_overflow_returns_false() -> None:
    """Malformed timestamp '0001-01-01T00:00:00+08:00' should return False."""
    s = [{"time": "0001-01-01T00:00:00+08:00", "running": 3}]
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    end = datetime(2026, 6, 15, 10, 3, 0, tzinfo=UTC)
    assert busy_window(s, start, end, 3) is False


def test_bad_bounds_start_after_end_returns_false() -> None:
    """Start after end in UTC should return False."""
    s = _samples([datetime(2026, 6, 15, 10, 0, 1, tzinfo=UTC)], 3)
    start = datetime(2026, 6, 15, 10, 3, 0, tzinfo=UTC)
    end = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    assert busy_window(s, start, end, 3) is False


def test_dst_fold_window_returns_true() -> None:
    """A 90-second window across a DST fold with two samples should pass."""
    tz = ZoneInfo("America/Los_Angeles")
    start = datetime(2026, 11, 1, 1, 59, 30, tzinfo=tz, fold=0)
    end = datetime(2026, 11, 1, 1, 1, 0, tzinfo=tz, fold=1)
    s1 = datetime(2026, 11, 1, 1, 59, 30, tzinfo=tz, fold=0)
    s2 = datetime(2026, 11, 1, 1, 0, 30, tzinfo=tz, fold=1)
    s = _samples([s1, s2], 3)
    assert busy_window(s, start, end, 3) is True


def test_dst_fold_reverse_returns_false() -> None:
    """Reverse fold bounds (end before start in UTC) should return False."""
    tz = ZoneInfo("America/Los_Angeles")
    start = datetime(2026, 11, 1, 1, 1, 0, tzinfo=tz, fold=1)
    end = datetime(2026, 11, 1, 1, 59, 30, tzinfo=tz, fold=0)
    s1 = datetime(2026, 11, 1, 1, 59, 30, tzinfo=tz, fold=0)
    s2 = datetime(2026, 11, 1, 1, 1, 0, tzinfo=tz, fold=1)
    s = _samples([s1, s2], 3)
    assert busy_window(s, start, end, 3) is False


def test_normal_path_still_works() -> None:
    """Normal path with valid UTC samples should still pass."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    end = datetime(2026, 6, 15, 10, 3, 0, tzinfo=UTC)
    s1 = datetime(2026, 6, 15, 10, 0, 1, tzinfo=UTC)
    s2 = datetime(2026, 6, 15, 10, 1, 30, tzinfo=UTC)
    s = _samples([s1, s2], 3)
    assert busy_window(s, start, end, 3) is True


def test_naive_start_returns_false() -> None:
    """Naive start datetime should return False."""
    s = _samples([datetime(2026, 6, 15, 10, 0, 1, tzinfo=UTC)], 3)
    start = datetime(2026, 6, 15, 10, 0, 0)
    end = datetime(2026, 6, 15, 10, 3, 0, tzinfo=UTC)
    assert busy_window(s, start, end, 3) is False


def test_naive_end_returns_false() -> None:
    """Naive end datetime should return False."""
    s = _samples([datetime(2026, 6, 15, 10, 0, 1, tzinfo=UTC)], 3)
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    end = datetime(2026, 6, 15, 10, 3, 0)
    assert busy_window(s, start, end, 3) is False


def test_sample_with_overflow_timestamp_returns_false() -> None:
    """Sample with overflow timestamp should return False."""
    s = [{"time": "0001-01-01T00:00:00+05:00", "running": 3}]
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    end = datetime(2026, 6, 15, 10, 3, 0, tzinfo=UTC)
    assert busy_window(s, start, end, 3) is False
