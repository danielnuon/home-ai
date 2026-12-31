"""Tests for rejecting unusable durations and timestamps in slot_coverage."""

import os
import sys
from datetime import UTC, datetime, tzinfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "local-coder"))

import slot_coverage


class NoneTzInfo(tzinfo):
    """A tzinfo whose utcoffset always returns None."""

    def utcoffset(self, dt):
        """Return the UTC offset."""
        return None

    def tzname(self, dt):
        """Return the timezone name."""
        return "NoneTz"

    def dst(self, dt):
        """Return the DST offset."""
        return None


def _good_row():
    """Return a valid completion row for testing."""
    return {
        "id": "x",
        "attempt": 1,
        "job": "code",
        "lane": "local",
        "result": "review",
        "wall_s": 1,
        "finish": "2026-01-01T00:01:00+00:00",
    }


def _stable_midnight():
    """Return stable_since as midnight UTC."""
    return datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)


def test_valid_good_completion_is_covered():
    """A good single completion with id x attempt 1 returns True."""
    rows = [_good_row()]
    stable_since = _stable_midnight()
    assert slot_coverage.covers_attempts(rows, stable_since) is True


def test_wall_s_too_large_is_rejected():
    """wall_s of 10**400 is rejected, not raising."""
    row = _good_row()
    row["wall_s"] = 10**400
    rows = [row]
    stable_since = _stable_midnight()
    assert slot_coverage.covers_attempts(rows, stable_since) is False


def test_wall_s_true_is_rejected():
    """wall_s as True is rejected."""
    row = _good_row()
    row["wall_s"] = True
    rows = [row]
    stable_since = _stable_midnight()
    assert slot_coverage.covers_attempts(rows, stable_since) is False


def test_wall_s_infinity_is_rejected():
    """wall_s as float('inf') is rejected."""
    row = _good_row()
    row["wall_s"] = float("inf")
    rows = [row]
    stable_since = _stable_midnight()
    assert slot_coverage.covers_attempts(rows, stable_since) is False


def test_time_as_datetime_object_is_rejected():
    """time as a datetime object is rejected."""
    row = _good_row()
    row["finish"] = datetime(2026, 1, 1, 0, 1, 0, tzinfo=UTC)
    rows = [row]
    stable_since = _stable_midnight()
    assert slot_coverage.covers_attempts(rows, stable_since) is False


def test_time_is_none_is_rejected():
    """time as None is rejected."""
    row = _good_row()
    row["finish"] = None
    rows = [row]
    stable_since = _stable_midnight()
    assert slot_coverage.covers_attempts(rows, stable_since) is False


def test_time_malformed_iso_is_rejected():
    """time as malformed ISO string is rejected."""
    row = _good_row()
    row["finish"] = "not-a-date"
    rows = [row]
    stable_since = _stable_midnight()
    assert slot_coverage.covers_attempts(rows, stable_since) is False


def test_time_naive_iso_str_is_rejected():
    """time as naive ISO string (no tz) is rejected."""
    row = _good_row()
    row["finish"] = "2026-01-01T00:01:00"
    rows = [row]
    stable_since = _stable_midnight()
    assert slot_coverage.covers_attempts(rows, stable_since) is False


def test_custom_tzinfo_utcoffset_none_is_rejected():
    """Custom tzinfo with utcoffset returning None causes rejection."""
    row = _good_row()
    row["finish"] = "2026-01-01T00:01:00+00:00"
    # Replace the finish with one parsed using the custom tzinfo
    row["finish"] = datetime(2026, 1, 1, 0, 1, 0, tzinfo=NoneTzInfo()).isoformat()
    rows = [row]
    stable_since = _stable_midnight()
    assert slot_coverage.covers_attempts(rows, stable_since) is False


def test_valid_aware_offset_plus_03_00_at_03_01_is_accepted():
    """Valid aware datetime with offset +03:00 at 03:01 is accepted."""
    row = _good_row()
    row["finish"] = "2026-01-01T03:01:00+03:00"
    rows = [row]
    stable_since = _stable_midnight()
    assert slot_coverage.covers_attempts(rows, stable_since) is True
