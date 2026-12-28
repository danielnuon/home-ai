"""Tests for in_window with non-standard UTC offsets and bound validation."""

import sys
from datetime import UTC, datetime, timedelta, tzinfo
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_evidence = __import__("importlib").import_module("slot_evidence")


class _NoneOffset(tzinfo):
    """tzinfo with tzinfo set but utcoffset returns None (naive-like)."""

    def utcoffset(self, dt: object) -> None:
        return None

    def tzname(self, dt: object) -> str:
        return "NoneOffset"

    def dst(self, dt: object) -> timedelta:
        return timedelta(0)


class _HugeOffset(tzinfo):
    """tzinfo returning an invalid offset of 28 hours."""

    def utcoffset(self, dt: object) -> timedelta:
        return timedelta(hours=28)

    def tzname(self, dt: object) -> str:
        return "UTC+28"

    def dst(self, dt: object) -> timedelta:
        return timedelta(0)


class _Plus14(tzinfo):
    """Fixed UTC+14 offset."""

    def utcoffset(self, dt: object) -> timedelta:
        return timedelta(hours=14)

    def tzname(self, dt: object) -> str:
        return "UTC+14"

    def dst(self, dt: object) -> timedelta:
        return timedelta(0)


class _Minus12(tzinfo):
    """Fixed UTC-12 offset."""

    def utcoffset(self, dt: object) -> timedelta:
        return timedelta(hours=-12)

    def tzname(self, dt: object) -> str:
        return "UTC-12"

    def dst(self, dt: object) -> timedelta:
        return timedelta(0)


class TestNaiveLikeBounds:
    """Bounds whose tzinfo exists but utcoffset returns None raise ValueError."""

    def test_start_none_offset_raises(self) -> None:
        """A start bound with utcoffset returning None raises ValueError."""
        tz = _NoneOffset()
        start = datetime(2024, 1, 1, tzinfo=tz)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)

    def test_end_none_offset_raises(self) -> None:
        """An end bound with utcoffset returning None raises ValueError."""
        tz = _NoneOffset()
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=tz)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)


class TestInvalidOffsetBounds:
    """Bounds with invalid offsets (e.g. 28 hours) raise ValueError."""

    def test_start_invalid_offset_raises(self) -> None:
        """A start bound with a 28-hour offset raises ValueError."""
        tz = _HugeOffset()
        start = datetime(2024, 1, 1, tzinfo=tz)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)

    def test_end_invalid_offset_raises(self) -> None:
        """An end bound with a 28-hour offset raises ValueError."""
        tz = _HugeOffset()
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=tz)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)


class TestOverflowBounds:
    """Bounds that overflow when converted to UTC raise ValueError."""

    def test_year1_plus14_start_raises(self) -> None:
        """Year-1 midnight with +14:00 overflows on conversion."""
        tz = _Plus14()
        start = datetime(1, 1, 1, tzinfo=tz)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)

    def test_year9999_minus12_end_raises(self) -> None:
        """9999-12-31 23:59 with -12:00 overflows on conversion."""
        tz = _Minus12()
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(9999, 12, 31, 23, 59, tzinfo=tz)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)


class TestStartGreaterThanOrEqualToEnd:
    """start >= end after UTC conversion raises ValueError."""

    def test_equal_bounds_raises(self) -> None:
        """Equal start and end in UTC raises ValueError."""
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 1, tzinfo=UTC)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)

    def test_start_after_end_raises(self) -> None:
        """Start later than end in UTC raises ValueError."""
        start = datetime(2024, 1, 2, tzinfo=UTC)
        end = datetime(2024, 1, 1, tzinfo=UTC)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)

    def test_crossed_offsets_start_after_end_raises(self) -> None:
        """Start with -12:00 and end with +14:00 where start UTC >= end UTC."""
        start = datetime(2024, 1, 1, 0, 0, tzinfo=_Minus12())
        end = datetime(2024, 1, 1, 0, 0, tzinfo=_Plus14())
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)


class TestValidOffsetWindows:
    """Valid windows with mixed offsets work correctly."""

    def test_mixed_offset_window(self) -> None:
        """Start with -12:00 and end with +14:00 is a valid wide window."""
        start = datetime(2024, 1, 1, 0, 0, tzinfo=_Minus12())
        end = datetime(2024, 1, 3, 0, 0, tzinfo=_Plus14())
        row = {"time": "2024-01-01T12:00:00+00:00"}
        result = slot_evidence.in_window([row], start, end)
        assert result == [row]

    def test_non_utc_bounds(self) -> None:
        """Bounds with non-UTC offsets filter rows correctly."""
        start = datetime(2024, 1, 1, 0, 0, tzinfo=_Plus5())
        end = datetime(2024, 1, 2, 0, 0, tzinfo=_Plus5())
        row = {"time": "2024-01-01T05:00:00+00:00"}
        result = slot_evidence.in_window([row], start, end)
        assert result == [row]


class _Plus5(tzinfo):
    """Fixed UTC+5 offset."""

    def utcoffset(self, dt: object) -> timedelta:
        return timedelta(hours=5)

    def tzname(self, dt: object) -> str:
        return "UTC+5"

    def dst(self, dt: object) -> timedelta:
        return timedelta(0)


class TestNormalPath:
    """Ordinary results with well-behaved inputs."""

    def test_normal_utc_rows(self) -> None:
        """Standard UTC rows are filtered correctly."""
        rows = [
            {"time": "2024-01-01T00:00:00+00:00"},
            {"time": "2024-01-01T12:00:00+00:00"},
            {"time": "2024-01-02T00:00:00+00:00"},
        ]
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        result = slot_evidence.in_window(rows, start, end)
        assert len(result) == 2

    def test_non_utc_offset_rows(self) -> None:
        """Rows with non-UTC offsets are compared correctly in UTC."""
        rows = [
            {"time": "2024-01-01T10:00:00+05:00"},
            {"time": "2024-01-01T14:00:00-05:00"},
        ]
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        result = slot_evidence.in_window(rows, start, end)
        assert len(result) == 2

    def test_empty_rows(self) -> None:
        """Empty rows list returns empty list."""
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        result = slot_evidence.in_window([], start, end)
        assert result == []
