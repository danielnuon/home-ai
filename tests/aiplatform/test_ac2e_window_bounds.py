"""Tests for in_window: restrict concurrency evidence to one UTC measurement interval."""

import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_evidence = __import__("importlib").import_module("slot_evidence")

UTC = UTC


class TestInWindowBasic:
    """Basic inclusion and exclusion checks."""

    def test_empty_rows(self) -> None:
        """Return empty list when no rows are supplied."""
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([], start, end) == []

    def test_single_row_inside(self) -> None:
        """Return the row when its time is inside [start, end)."""
        row = {"time": "2024-01-01T12:00:00+00:00"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == [row]

    def test_single_row_outside(self) -> None:
        """Drop the row when its time is outside [start, end)."""
        row = {"time": "2024-01-03T00:00:00+00:00"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == []

    def test_start_inclusive(self) -> None:
        """Include rows whose time equals start."""
        row = {"time": "2024-01-01T00:00:00+00:00"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == [row]

    def test_end_exclusive(self) -> None:
        """Exclude rows whose time equals end."""
        row = {"time": "2024-01-02T00:00:00+00:00"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == []

    def test_just_inside_start(self) -> None:
        """Include rows just after start."""
        row = {"time": "2024-01-01T00:00:01+00:00"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == [row]

    def test_just_before_end(self) -> None:
        """Include rows just before end."""
        row = {"time": "2024-01-01T23:59:59+00:00"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == [row]


class TestInWindowNonUTC:
    """Rows with non-UTC offsets."""

    def test_positive_offset(self) -> None:
        """Row with positive offset is compared in UTC."""
        row = {"time": "2024-01-01T05:00:00+05:00"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == [row]

    def test_negative_offset(self) -> None:
        """Row with negative offset is compared in UTC."""
        row = {"time": "2023-12-31T19:00:00-05:00"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == [row]

    def test_z_suffix(self) -> None:
        """Row with Z suffix is treated as UTC."""
        row = {"time": "2024-01-01T12:00:00Z"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == [row]

    def test_dst_fold_boundary(self) -> None:
        """Handle timestamps around DST fold correctly in UTC comparison."""
        # 2024-11-03 01:30:00 EDT = 2024-11-03 05:30:00 UTC
        start = datetime(2024, 11, 3, 5, 0, tzinfo=UTC)
        end = datetime(2024, 11, 3, 6, 0, tzinfo=UTC)
        row = {"time": "2024-11-03T01:30:00-04:00"}
        assert slot_evidence.in_window([row], start, end) == [row]


class TestInWindowMalformed:
    """Malformed, missing, naive and duplicate rows."""

    def test_missing_time_key(self) -> None:
        """Drop rows without a time key."""
        row = {"other": "data"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == []

    def test_naive_timestamp(self) -> None:
        """Drop rows with naive timestamps."""
        row = {"time": "2024-01-01T12:00:00"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == []

    def test_malformed_timestamp(self) -> None:
        """Drop rows with unparseable timestamps."""
        row = {"time": "not-a-date"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == []

    def test_non_string_time(self) -> None:
        """Drop rows where time is not a string."""
        row = {"time": 12345}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == []

    def test_non_mapping_row(self) -> None:
        """Drop rows that are not mappings."""
        row = "just a string"
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row], start, end) == []

    def test_duplicate_rows_preserved(self) -> None:
        """Preserve duplicate rows in output."""
        row = {"time": "2024-01-01T12:00:00+00:00"}
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window([row, row], start, end) == [row, row]


class TestInWindowOrder:
    """Input order and duplicates are preserved."""

    def test_order_preserved(self) -> None:
        """Output rows preserve input order."""
        rows = [
            {"time": "2024-01-02T00:00:00+00:00"},
            {"time": "2024-01-01T12:00:00+00:00"},
            {"time": "2024-01-01T06:00:00+00:00"},
        ]
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        result = slot_evidence.in_window(rows, start, end)
        assert result == [rows[1], rows[2]]

    def test_generator_input(self) -> None:
        """Accept a generator of rows."""

        def gen():
            yield {"time": "2024-01-01T12:00:00+00:00"}

        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        assert slot_evidence.in_window(gen(), start, end) == [{"time": "2024-01-01T12:00:00+00:00"}]


class TestInWindowInvalidBounds:
    """Invalid interval bounds raise ValueError."""

    def test_naive_start(self) -> None:
        """Raise ValueError when start is naive."""
        start = datetime(2024, 1, 1)
        end = datetime(2024, 1, 2, tzinfo=UTC)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)

    def test_naive_end(self) -> None:
        """Raise ValueError when end is naive."""
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 2)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)

    def test_start_equals_end(self) -> None:
        """Raise ValueError when start equals end."""
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 1, tzinfo=UTC)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)

    def test_start_after_end(self) -> None:
        """Raise ValueError when start is after end."""
        start = datetime(2024, 1, 2, tzinfo=UTC)
        end = datetime(2024, 1, 1, tzinfo=UTC)
        with pytest.raises(ValueError):
            slot_evidence.in_window([], start, end)
