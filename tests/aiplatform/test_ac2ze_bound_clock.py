"""Tests for bound validation edge cases in in_window."""

import sys
from datetime import UTC, datetime, timedelta, tzinfo
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_evidence = __import__("importlib").import_module("slot_evidence")


class _OverflowOffset(tzinfo):
    """tzinfo whose utcoffset raises OverflowError."""

    def utcoffset(self, dt: object) -> None:
        raise OverflowError("overflow")

    def tzname(self, dt: object) -> str:
        return "Overflow"

    def dst(self, dt: object) -> timedelta:
        return timedelta(0)


class _TypeErrorOffset(tzinfo):
    """tzinfo whose utcoffset raises TypeError."""

    def utcoffset(self, dt: object) -> None:
        raise TypeError("type error")

    def tzname(self, dt: object) -> str:
        return "TypeError"

    def dst(self, dt: object) -> timedelta:
        return timedelta(0)


class TestNonDatetimeBounds:
    """Passing non-datetime values for start or end must raise ValueError."""

    def test_start_is_string_raises(self) -> None:
        """A string as start bound raises ValueError."""
        end = datetime(2024, 1, 2, tzinfo=UTC)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], "2024-01-01", end)

    def test_start_is_none_raises(self) -> None:
        """None as start bound raises ValueError."""
        end = datetime(2024, 1, 2, tzinfo=UTC)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], None, end)

    def test_end_is_string_raises(self) -> None:
        """A string as end bound raises ValueError."""
        start = datetime(2024, 1, 1, tzinfo=UTC)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, "2024-01-02")

    def test_end_is_none_raises(self) -> None:
        """None as end bound raises ValueError."""
        start = datetime(2024, 1, 1, tzinfo=UTC)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, None)


class TestBrokenTzinfoBounds:
    """Bounds with broken tzinfo that raises on offset must raise ValueError."""

    def test_start_overflow_offset_raises(self) -> None:
        """A start with tzinfo raising OverflowError on offset raises ValueError."""
        tz = _OverflowOffset()
        start = datetime(2024, 1, 1, tzinfo=tz)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)

    def test_start_typeerror_offset_raises(self) -> None:
        """A start with tzinfo raising TypeError on offset raises ValueError."""
        tz = _TypeErrorOffset()
        start = datetime(2024, 1, 1, tzinfo=tz)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)

    def test_end_overflow_offset_raises(self) -> None:
        """An end with tzinfo raising OverflowError on offset raises ValueError."""
        tz = _OverflowOffset()
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=tz)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)

    def test_end_typeerror_offset_raises(self) -> None:
        """An end with tzinfo raising TypeError on offset raises ValueError."""
        tz = _TypeErrorOffset()
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=tz)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)


class TestNormalBoundsStillWork:
    """Real dates with working offsets should still work correctly."""

    def test_utc_bounds_filter_correctly(self) -> None:
        """Standard UTC bounds filter rows correctly."""
        rows = [
            {"time": "2024-01-01T00:00:00+00:00"},
            {"time": "2024-01-01T12:00:00+00:00"},
            {"time": "2024-01-02T00:00:00+00:00"},
        ]
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        result = slot_evidence.in_window(rows, start, end)
        assert len(result) == 2

    def test_non_utc_bounds_filter_correctly(self) -> None:
        """Bounds with non-UTC offsets filter rows correctly."""

        class _Plus5(tzinfo):
            def utcoffset(self, dt: object) -> timedelta:
                return timedelta(hours=5)

            def tzname(self, dt: object) -> str:
                return "UTC+5"

            def dst(self, dt: object) -> timedelta:
                return timedelta(0)

        start = datetime(2024, 1, 1, 0, 0, tzinfo=_Plus5())
        end = datetime(2024, 1, 2, 0, 0, tzinfo=_Plus5())
        row = {"time": "2024-01-01T05:00:00+00:00"}
        result = slot_evidence.in_window([row], start, end)
        assert result == [row]
