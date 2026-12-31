"""Tests for UTC offset validation in busy_window.

Verifies that busy_window rejects datetimes with missing utcoffset,
overflow during UTC conversion, and invalid offsets.
"""

import sys
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_windows = __import__("importlib").import_module("slot_windows")
busy_window = slot_windows.busy_window


class NaiveOnUtcOffset(tzinfo):
    """tzinfo subclass that reports None from utcoffset."""

    def utcoffset(self, dt: datetime | None) -> None:
        """Return None to signal a naive offset."""
        return None

    def tzname(self, dt: datetime | None) -> str:
        """Return the name for this tzinfo."""
        return "naive"

    def dst(self, dt: datetime | None) -> None:
        """Return no DST adjustment."""
        return None


class BadOffsetTz(tzinfo):
    """tzinfo subclass returning an invalid offset of 28 hours."""

    def utcoffset(self, dt: datetime | None) -> timedelta:
        """Return an invalid 28-hour offset."""
        return timedelta(hours=28)

    def tzname(self, dt: datetime | None) -> str:
        """Return the name for this tzinfo."""
        return "bad"

    def dst(self, dt: datetime | None) -> None:
        """Return no DST adjustment."""
        return None


def _ts(dt: datetime) -> str:
    """Format datetime as ISO string."""
    return dt.isoformat()


def _samples(times: list[datetime], n: int) -> list[dict]:
    """Build sample list with running=n for each time."""
    return [{"time": _ts(t), "running": n} for t in times]


# ── Valid offset windows ──────────────────────────────────────────────


def test_valid_utc_window() -> None:
    """Valid UTC window with two samples should pass."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    end = datetime(2026, 6, 15, 10, 3, 1, tzinfo=UTC)
    s = _samples(
        [start + timedelta(seconds=1), start + timedelta(seconds=91)],
        3,
    )
    assert busy_window(s, start, end, 3) is True


def test_valid_mixed_offset_window() -> None:
    """Valid window with mixed UTC offsets should pass."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=timezone(timedelta(hours=5)))
    end = datetime(2026, 6, 15, 10, 3, 1, tzinfo=timezone(timedelta(hours=5)))
    s = _samples(
        [start + timedelta(seconds=1), start + timedelta(seconds=91)],
        3,
    )
    assert busy_window(s, start, end, 3) is True


def test_valid_different_offsets_each_bound() -> None:
    """Window with start and end having different valid offsets."""
    # start at 10:00+05:00 = 05:00 UTC, end at 05:03:01+00:00 = 05:03:01 UTC
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=timezone(timedelta(hours=5)))
    end = datetime(2026, 6, 15, 5, 3, 1, tzinfo=UTC)
    s = _samples(
        [start + timedelta(seconds=1), start + timedelta(seconds=91)],
        3,
    )
    assert busy_window(s, start, end, 3) is True


# ── Naive-on-utcoffset on start bound ─────────────────────────────────


def test_naive_utcoffset_start() -> None:
    """Start with tzinfo returning None utcoffset should return False."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=NaiveOnUtcOffset())
    end = datetime(2026, 6, 15, 10, 3, 1, tzinfo=UTC)
    s = _samples(
        [start + timedelta(seconds=1), start + timedelta(seconds=91)],
        3,
    )
    assert busy_window(s, start, end, 3) is False


# ── Naive-on-utcoffset on end bound ───────────────────────────────────


def test_naive_utcoffset_end() -> None:
    """End with tzinfo returning None utcoffset should return False."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    end = datetime(2026, 6, 15, 10, 3, 1, tzinfo=NaiveOnUtcOffset())
    s = _samples(
        [start + timedelta(seconds=1), start + timedelta(seconds=91)],
        3,
    )
    assert busy_window(s, start, end, 3) is False


# ── Naive-on-utcoffset in sample ──────────────────────────────────────


def test_naive_utcoffset_sample_time() -> None:
    """Sample time with tzinfo returning None utcoffset should return False."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    end = datetime(2026, 6, 15, 10, 3, 1, tzinfo=UTC)
    naive_sample = datetime(2026, 6, 15, 10, 0, 1, tzinfo=NaiveOnUtcOffset())
    s = _samples([start + timedelta(seconds=1), naive_sample], 3)
    assert busy_window(s, start, end, 3) is False


# ── Invalid offset (28 hours) ─────────────────────────────────────────


def test_invalid_offset_start() -> None:
    """Start with 28-hour offset should return False."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=BadOffsetTz())
    end = datetime(2026, 6, 15, 10, 3, 1, tzinfo=UTC)
    s: list[dict] = []
    assert busy_window(s, start, end, 3) is False


def test_invalid_offset_end() -> None:
    """End with 28-hour offset should return False."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    end = datetime(2026, 6, 15, 10, 3, 1, tzinfo=BadOffsetTz())
    s: list[dict] = []
    assert busy_window(s, start, end, 3) is False


# ── UTC conversion overflow ───────────────────────────────────────────


def test_overflow_start_year1() -> None:
    """Year 1 midnight +14:00 on start causes overflow, should return False."""
    start = datetime.fromisoformat("0001-01-01T00:00:00+14:00")
    end = datetime(9999, 12, 31, 23, 59, 0, tzinfo=UTC)
    s: list[dict] = []
    assert busy_window(s, start, end, 3) is False


def test_overflow_end_year9999() -> None:
    """Year 9999 23:59 -12:00 on end causes overflow, should return False."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    end = datetime.fromisoformat("9999-12-31T23:59:00-12:00")
    s: list[dict] = []
    assert busy_window(s, start, end, 3) is False


def test_overflow_start_in_sample() -> None:
    """Sample with year 1 +14:00 causes overflow, should return False."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    end = datetime(2026, 6, 15, 10, 3, 1, tzinfo=UTC)
    overflow_dt = datetime.fromisoformat("0001-01-01T00:00:00+14:00")
    s = _samples([start + timedelta(seconds=1), overflow_dt], 3)
    assert busy_window(s, start, end, 3) is False


# ── start >= end ──────────────────────────────────────────────────────


def test_start_equals_end() -> None:
    """start == end should return False."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    end = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    s: list[dict] = []
    assert busy_window(s, start, end, 3) is False


def test_start_after_end() -> None:
    """start > end should return False."""
    start = datetime(2026, 6, 15, 10, 5, 0, tzinfo=UTC)
    end = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    s: list[dict] = []
    assert busy_window(s, start, end, 3) is False
