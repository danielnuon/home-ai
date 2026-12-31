"""Tests for clock offset edge cases in slot_coverage.covers_attempts.

Exercises valid completions, string stable_since, and tzinfo utcoffset errors.
"""

import importlib
import sys
from datetime import datetime, timedelta, tzinfo
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_coverage = importlib.import_module("slot_coverage")


class TinyTz(tzinfo):
    """A tzinfo subclass that returns None for dt=None and timedelta(0) for a real date."""

    def utcoffset(self, dt):
        """Return None for dt=None, timedelta(0) otherwise."""
        if dt is None:
            return None
        return timedelta(0)

    def tzname(self, dt):
        """Return the timezone name."""
        return "UTC"

    def dst(self, dt):
        """Return no daylight saving time offset."""
        return None


class TestValidCompletionWithTinyTz:
    """Valid completion 10s after stable_since with wall_s=5 should return True."""

    def test_valid_completion_tiny_tz(self) -> None:
        """One valid completion 10 seconds after stable_since with wall_s=5 requires True."""
        stable = datetime(2026, 1, 1, 0, 0, 0, tzinfo=TinyTz())
        completion_time = datetime(2026, 1, 1, 0, 0, 10, tzinfo=TinyTz())
        row = {
            "id": "t1",
            "attempt": 1,
            "time": completion_time.isoformat(),
            "lane": "local",
            "job": "code",
            "result": "review",
            "wall_s": 5,
        }
        assert slot_coverage.covers_attempts([row], stable) is True


class TestStringStableSince:
    """A string stable_since must be rejected by covers_attempts."""

    def test_string_stable_since(self) -> None:
        """A string stable_since causes rejection."""
        stable = "2026-01-01T00:00:00+00:00"
        row = {
            "id": "t1",
            "attempt": 1,
            "time": "2026-01-01T00:00:10+00:00",
            "lane": "local",
            "job": "code",
            "result": "review",
            "wall_s": 5,
        }
        assert slot_coverage.covers_attempts([row], stable) is False


class TestTzinfoUtcoffsetErrors:
    """tzinfo whose utcoffset raises errors must cause rejection."""

    def test_utcoffset_overflow_error(self) -> None:
        """tzinfo utcoffset raising OverflowError causes rejection."""

        class OverflowTz(tzinfo):
            def utcoffset(self, dt):
                raise OverflowError

            def tzname(self, dt):
                return "UTC"

            def dst(self, dt):
                return None

        stable = datetime(2026, 1, 1, 0, 0, 0, tzinfo=OverflowTz())
        row = {
            "id": "t1",
            "attempt": 1,
            "time": "2026-01-01T00:00:10+00:00",
            "lane": "local",
            "job": "code",
            "result": "review",
            "wall_s": 5,
        }
        assert slot_coverage.covers_attempts([row], stable) is False

    def test_utcoffset_type_error(self) -> None:
        """tzinfo utcoffset raising TypeError causes rejection."""

        class TypeErrorTz(tzinfo):
            def utcoffset(self, dt):
                raise TypeError

            def tzname(self, dt):
                return "UTC"

            def dst(self, dt):
                return None

        stable = datetime(2026, 1, 1, 0, 0, 0, tzinfo=TypeErrorTz())
        row = {
            "id": "t1",
            "attempt": 1,
            "time": "2026-01-01T00:00:10+00:00",
            "lane": "local",
            "job": "code",
            "result": "review",
            "wall_s": 5,
        }
        assert slot_coverage.covers_attempts([row], stable) is False

    def test_utcoffset_value_error(self) -> None:
        """tzinfo utcoffset raising ValueError causes rejection."""

        class ValueErrorTz(tzinfo):
            def utcoffset(self, dt):
                raise ValueError

            def tzname(self, dt):
                return "UTC"

            def dst(self, dt):
                return None

        stable = datetime(2026, 1, 1, 0, 0, 0, tzinfo=ValueErrorTz())
        row = {
            "id": "t1",
            "attempt": 1,
            "time": "2026-01-01T00:00:10+00:00",
            "lane": "local",
            "job": "code",
            "result": "review",
            "wall_s": 5,
        }
        assert slot_coverage.covers_attempts([row], stable) is False
