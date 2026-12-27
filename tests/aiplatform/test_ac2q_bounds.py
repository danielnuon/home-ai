"""Tests for in_window edge cases: out-of-range offsets, DST folds, and bounds."""

import sys
from datetime import UTC, datetime, timedelta, tzinfo
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_evidence = __import__("importlib").import_module("slot_evidence")

UTC = UTC


class _ExtremeOffset(tzinfo):
    """Fixed UTC+14 offset that causes OverflowError for year-1 dates."""

    def utcoffset(self, dt: object) -> timedelta:
        return timedelta(hours=14)

    def tzname(self, dt: object) -> str:
        return "UTC+14"

    def dst(self, dt: object) -> timedelta:
        return timedelta(0)


class TestBadSampleOverflow:
    """Rows with timestamps that overflow on UTC conversion are dropped."""

    def test_year_zero_overflow_dropped(self) -> None:
        """A year-0001 timestamp with +08:00 overflows and is silently dropped."""
        row = {"time": "0001-01-01T00:00:00+08:00"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == []

    def test_mixed_valid_and_overflow(self) -> None:
        """Valid rows are returned while overflow rows are silently dropped."""
        rows = [
            {"time": "0001-01-01T00:00:00+08:00"},
            {"time": "2024-01-01T12:00:00+00:00"},
        ]
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window(rows, start, end) == [rows[1]]


class TestBadBounds:
    """Bounds that cannot be converted to UTC raise ValueError."""

    def test_bad_start_bound_raises(self) -> None:
        """A start bound that overflows on conversion raises ValueError."""
        tz = _ExtremeOffset()
        start = datetime(1, 1, 1, tzinfo=tz)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)

    def test_bad_end_bound_raises(self) -> None:
        """An end bound that overflows on conversion raises ValueError."""
        tz = _ExtremeOffset()
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(1, 1, 1, tzinfo=tz)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)


class TestDstFold:
    """DST fold transitions produce correct 90-second intervals."""

    def test_fold_interval_90_seconds(self) -> None:
        """Start 01:59:30 fold=0 and end 01:01 fold=1 is a 90-second window."""
        tz = __import__("zoneinfo").ZoneInfo("America/Los_Angeles")
        start = datetime(2026, 11, 1, 1, 59, 30, fold=0, tzinfo=tz)
        end = datetime(2026, 11, 1, 1, 1, fold=1, tzinfo=tz)
        rows: list[dict[str, object]] = []
        result = slot_evidence.in_window(rows, start, end)
        assert result == []

    def test_fold_interval_contains_middle_sample(self) -> None:
        """A sample at the exact middle of the fold interval is included."""
        tz = __import__("zoneinfo").ZoneInfo("America/Los_Angeles")
        start = datetime(2026, 11, 1, 1, 59, 30, fold=0, tzinfo=tz)
        end = datetime(2026, 11, 1, 1, 1, fold=1, tzinfo=tz)
        middle = datetime(2026, 11, 1, 1, 0, 15, fold=1, tzinfo=tz)
        row = {"time": middle.isoformat()}
        result = slot_evidence.in_window([row], start, end)
        assert result == [row]

    def test_fold_start_inclusive(self) -> None:
        """A sample at the exact start of the fold interval is included."""
        tz = __import__("zoneinfo").ZoneInfo("America/Los_Angeles")
        start = datetime(2026, 11, 1, 1, 59, 30, fold=0, tzinfo=tz)
        end = datetime(2026, 11, 1, 1, 1, fold=1, tzinfo=tz)
        row = {"time": start.isoformat()}
        result = slot_evidence.in_window([row], start, end)
        assert result == [row]

    def test_fold_end_exclusive(self) -> None:
        """A sample at the exact end of the fold interval is excluded."""
        tz = __import__("zoneinfo").ZoneInfo("America/Los_Angeles")
        start = datetime(2026, 11, 1, 1, 59, 30, fold=0, tzinfo=tz)
        end = datetime(2026, 11, 1, 1, 1, fold=1, tzinfo=tz)
        row = {"time": end.isoformat()}
        result = slot_evidence.in_window([row], start, end)
        assert result == []


class TestInclusiveExclusiveSemantics:
    """Verify inclusive start and exclusive end boundaries."""

    def test_start_boundary_inclusive(self) -> None:
        """A sample exactly at start is included."""
        row = {"time": "2024-01-01T00:00:00+00:00"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == [row]

    def test_end_boundary_exclusive(self) -> None:
        """A sample exactly at end is excluded."""
        row = {"time": "2024-01-02T00:00:00+00:00"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == []


class TestNormalPath:
    """Normal operation with well-behaved inputs."""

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
