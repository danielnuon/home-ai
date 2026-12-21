"""Tests for merge_trace.candidates — factory merge escape selection."""

import sys
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import importlib

merge_trace = importlib.import_module("merge_trace")

# UTC is imported from datetime


def _dt(year: int, month: int, day: int, hour: int = 0) -> datetime:
    """Return a timezone-aware UTC datetime."""
    return datetime(year, month, day, hour, tzinfo=UTC)


class TestBasicSelection:
    """Basic happy-path selection of candidates."""

    def test_single_candidate_within_window(self) -> None:
        """One merge 10 days before fix is selected."""
        fixed = _dt(2026, 1, 15)
        merges = {"abc123": _dt(2026, 1, 5)}
        result = merge_trace.candidates(["abc123"], merges, fixed)
        assert result == ["abc123"]

    def test_multiple_candidates_in_order(self) -> None:
        """Multiple merges within window returned in blamed order."""
        fixed = _dt(2026, 1, 15)
        merges = {
            "aaa": _dt(2026, 1, 10),
            "bbb": _dt(2026, 1, 5),
            "ccc": _dt(2026, 1, 1),
        }
        result = merge_trace.candidates(["aaa", "bbb", "ccc"], merges, fixed)
        assert result == ["aaa", "bbb", "ccc"]

    def test_empty_blamed(self) -> None:
        """No blamed SHAs yields empty result."""
        fixed = _dt(2026, 1, 15)
        result = merge_trace.candidates([], {}, fixed)
        assert result == []


class TestBoundary30Days:
    """Edge cases around the 30-day window boundary."""

    def test_exact_30_days_included(self) -> None:
        """Merge exactly 30 days before fix is included."""
        fixed = _dt(2026, 1, 15)
        merges = {"sha": _dt(2025, 12, 16)}
        result = merge_trace.candidates(["sha"], merges, fixed)
        assert result == ["sha"]

    def test_30_days_plus_one_microsecond_excluded(self) -> None:
        """Merge 30 days + 1 µs before fix is excluded."""
        fixed = _dt(2026, 1, 15)
        merges = {"sha": fixed - timedelta(days=30, microseconds=1)}
        result = merge_trace.candidates(["sha"], merges, fixed)
        assert result == []

    def test_future_merge_excluded(self) -> None:
        """Merge after the fix is excluded."""
        fixed = _dt(2026, 1, 15)
        merges = {"sha": _dt(2026, 1, 20)}
        result = merge_trace.candidates(["sha"], merges, fixed)
        assert result == []

    def test_matching_instant_included(self) -> None:
        """Merge at the same instant as fix is included."""
        fixed = _dt(2026, 1, 15)
        merges = {"sha": fixed}
        result = merge_trace.candidates(["sha"], merges, fixed)
        assert result == ["sha"]


class TestDuplicates:
    """Duplicate handling in blamed list."""

    def test_duplicate_blamed_sha(self) -> None:
        """Duplicate SHAs in blamed appear only once in result."""
        fixed = _dt(2026, 1, 15)
        merges = {"sha": _dt(2026, 1, 10)}
        result = merge_trace.candidates(["sha", "sha", "sha"], merges, fixed)
        assert result == ["sha"]

    def test_duplicate_with_unknown(self) -> None:
        """Duplicates of unknown SHAs are ignored."""
        fixed = _dt(2026, 1, 15)
        merges = {}
        result = merge_trace.candidates(["unknown", "unknown"], merges, fixed)
        assert result == []


class TestUnknownAndShortPrefix:
    """Handling of unknown SHAs and short prefixes."""

    def test_unknown_sha_skipped(self) -> None:
        """SHA not in merges is silently skipped."""
        fixed = _dt(2026, 1, 15)
        merges = {"known": _dt(2026, 1, 10)}
        result = merge_trace.candidates(["unknown", "known"], merges, fixed)
        assert result == ["known"]

    def test_short_prefix_not_matched(self) -> None:
        """Short prefix in blamed does not match full SHA in merges."""
        fixed = _dt(2026, 1, 15)
        merges = {"abcdef1234567890": _dt(2026, 1, 10)}
        result = merge_trace.candidates(["abcdef"], merges, fixed)
        assert result == []


class TestDifferentOffsets:
    """Merges with different timezone offsets but same UTC instant."""

    def test_different_offset_same_instant(self) -> None:
        """Merge with +05:00 offset at same UTC instant is selected."""
        fixed = _dt(2026, 1, 15)
        merge_tz = datetime(2026, 1, 15, 5, 0, 0, tzinfo=timezone(timedelta(hours=5)))
        merges = {"sha": merge_tz}
        result = merge_trace.candidates(["sha"], merges, fixed)
        assert result == ["sha"]

    def test_different_offset_outside_window(self) -> None:
        """Merge with different offset outside window is excluded."""
        fixed = _dt(2026, 1, 15)
        merge_tz = datetime(2025, 12, 15, 5, 0, 0, tzinfo=timezone(timedelta(hours=5)))
        merges = {"sha": merge_tz}
        result = merge_trace.candidates(["sha"], merges, fixed)
        assert result == []


class TestNaiveDatetime:
    """Validation that naive datetimes raise ValueError."""

    def test_naive_fixed_at_raises(self) -> None:
        """Naive fixed_at raises ValueError."""
        fixed_naive = datetime(2026, 1, 15)
        merges = {"sha": _dt(2026, 1, 10)}
        with pytest.raises(ValueError, match="fixed_at must be timezone-aware"):
            merge_trace.candidates(["sha"], merges, fixed_naive)

    def test_naive_merge_time_raises(self) -> None:
        """Naive merge timestamp raises ValueError."""
        fixed = _dt(2026, 1, 15)
        merges = {"sha": datetime(2026, 1, 10)}
        with pytest.raises(ValueError, match="must be timezone-aware"):
            merge_trace.candidates(["sha"], merges, fixed)


class TestNonFactory:
    """Non-factory merges are treated the same (no filtering by type)."""

    def test_non_factory_merge_in_window(self) -> None:
        """Non-factory merges within window are selected (no type filter)."""
        fixed = _dt(2026, 1, 15)
        merges = {"sha": _dt(2026, 1, 10)}
        result = merge_trace.candidates(["sha"], merges, fixed)
        assert result == ["sha"]


class TestNaiveOffset:
    """Regression: tzinfo exists but utcoffset() returns None."""

    def test_fixed_at_with_none_utcoffset_raises(self) -> None:
        """fixed_at with tzinfo but utcoffset() None raises ValueError."""

        class FakeTz(tzinfo):
            """tzinfo whose utcoffset and dst always return None."""

            def utcoffset(self, dt):
                return None

            def dst(self, dt):
                return None

            def tzname(self, dt):
                return "fake"

        fixed = datetime(2026, 1, 15, tzinfo=FakeTz())
        merges = {"sha": _dt(2026, 1, 10)}
        with pytest.raises(ValueError, match="fixed_at must be timezone-aware"):
            merge_trace.candidates(["sha"], merges, fixed)

    def test_merge_time_with_none_utcoffset_raises(self) -> None:
        """Merge timestamp with tzinfo but utcoffset() None raises ValueError."""

        class FakeTz(tzinfo):
            """tzinfo whose utcoffset and dst always return None."""

            def utcoffset(self, dt):
                return None

            def dst(self, dt):
                return None

            def tzname(self, dt):
                return "fake"

        fixed = _dt(2026, 1, 15)
        merges = {"abc123def456": datetime(2026, 1, 10, tzinfo=FakeTz())}
        with pytest.raises(
            ValueError, match="merge timestamp for abc123def456 must be timezone-aware"
        ):
            merge_trace.candidates(["abc123def456"], merges, fixed)
