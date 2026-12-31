"""Tests for boundary-clock offset handling in busy_window.

Verifies that busy_window rejects datetimes whose utcoffset raises
exceptions or returns None, and accepts valid two-row busy windows.
"""

import sys
from datetime import UTC, datetime, timedelta, tzinfo
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_windows = __import__("importlib").import_module("slot_windows")
busy_window = slot_windows.busy_window


class OverflowTz(tzinfo):
    """tzinfo subclass that raises OverflowError from utcoffset."""

    def utcoffset(self, dt: datetime | None) -> None:
        """Raise OverflowError to signal an unrepresentable offset."""
        raise OverflowError("overflow")

    def tzname(self, dt: datetime | None) -> str:
        """Return the name for this tzinfo."""
        return "overflow"

    def dst(self, dt: datetime | None) -> None:
        """Return no DST adjustment."""
        return None


class TypeErrTz(tzinfo):
    """tzinfo subclass that raises TypeError from utcoffset."""

    def utcoffset(self, dt: datetime | None) -> None:
        """Raise TypeError to signal an invalid offset."""
        raise TypeError("type error")

    def tzname(self, dt: datetime | None) -> str:
        """Return the name for this tzinfo."""
        return "typeerr"

    def dst(self, dt: datetime | None) -> None:
        """Return no DST adjustment."""
        return None


class ValueErrTz(tzinfo):
    """tzinfo subclass that raises ValueError from utcoffset."""

    def utcoffset(self, dt: datetime | None) -> None:
        """Raise ValueError to signal an invalid offset."""
        raise ValueError("value error")

    def tzname(self, dt: datetime | None) -> str:
        """Return the name for this tzinfo."""
        return "valueerr"

    def dst(self, dt: datetime | None) -> None:
        """Return no DST adjustment."""
        return None


class NoneWhenNoneTz(tzinfo):
    """tzinfo returning None for dt=None, zero timedelta for real dates."""

    def utcoffset(self, dt: datetime | None) -> timedelta | None:
        """Return None when dt is None, zero otherwise."""
        if dt is None:
            return None
        return timedelta(0)

    def tzname(self, dt: datetime | None) -> str:
        """Return the name for this tzinfo."""
        return "none_none"

    def dst(self, dt: datetime | None) -> None:
        """Return no DST adjustment."""
        return None


def test_overflow_on_start() -> None:
    """OverflowError from start.utcoffset should return False."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=OverflowTz())
    end = datetime(2026, 6, 15, 10, 3, 1, tzinfo=UTC)
    assert busy_window([], start, end, 4) is False


def test_overflow_on_end() -> None:
    """OverflowError from end.utcoffset should return False."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    end = datetime(2026, 6, 15, 10, 3, 1, tzinfo=OverflowTz())
    assert busy_window([], start, end, 4) is False


def test_type_error_on_start() -> None:
    """TypeError from start.utcoffset should return False."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=TypeErrTz())
    end = datetime(2026, 6, 15, 10, 3, 1, tzinfo=UTC)
    assert busy_window([], start, end, 4) is False


def test_type_error_on_end() -> None:
    """TypeError from end.utcoffset should return False."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    end = datetime(2026, 6, 15, 10, 3, 1, tzinfo=TypeErrTz())
    assert busy_window([], start, end, 4) is False


def test_value_error_on_start() -> None:
    """ValueError from start.utcoffset should return False."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=ValueErrTz())
    end = datetime(2026, 6, 15, 10, 3, 1, tzinfo=UTC)
    assert busy_window([], start, end, 4) is False


def test_value_error_on_end() -> None:
    """ValueError from end.utcoffset should return False."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    end = datetime(2026, 6, 15, 10, 3, 1, tzinfo=ValueErrTz())
    assert busy_window([], start, end, 4) is False


def test_valid_two_row_none_when_none_tz() -> None:
    """Valid two-row busy case with tzinfo returning None for dt=None."""
    start = datetime(2026, 6, 15, 10, 0, 0, tzinfo=NoneWhenNoneTz())
    end = datetime(2026, 6, 15, 10, 2, 0, tzinfo=NoneWhenNoneTz())
    s = [
        {"time": start.isoformat(), "running": 4},
        {"time": (start + timedelta(seconds=60)).isoformat(), "running": 4},
    ]
    assert busy_window(s, start, end, 4) is True
