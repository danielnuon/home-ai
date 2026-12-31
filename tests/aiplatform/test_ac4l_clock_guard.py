"""Tests for clock guard edge cases in slot_coverage.covers_attempts.

Exercises malformed clocks, stable_since=None, fractional wall_s margins,
and year-boundary UTC conversions without using the host time zone.
"""

import importlib
import sys
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_coverage = importlib.import_module("slot_coverage")

STABLE = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)


class TestMalformedClocks:
    """Malformed tzinfo and None stable_since must return False."""

    def test_stable_since_none(self) -> None:
        """stable_since=None returns False without raising."""
        row = {
            "id": "t1",
            "attempt": 1,
            "time": "2026-01-01T00:00:10+00:00",
            "lane": "local",
            "job": "code",
            "result": "review",
            "wall_s": 5.0,
        }
        assert slot_coverage.covers_attempts([row], None) is False

    def test_naive_stable_since(self) -> None:
        """A naive stable_since causes rejection."""
        naive_stable = datetime(2026, 1, 1, 0, 0, 0)
        row = {
            "id": "t1",
            "attempt": 1,
            "time": "2026-01-01T00:00:10+00:00",
            "lane": "local",
            "job": "code",
            "result": "review",
            "wall_s": 5.0,
        }
        assert slot_coverage.covers_attempts([row], naive_stable) is False

    def test_naive_time_string(self) -> None:
        """A naive datetime time string is rejected."""
        naive_time = "2026-01-01T00:00:10"
        row = {
            "id": "t1",
            "attempt": 1,
            "time": naive_time,
            "lane": "local",
            "job": "code",
            "result": "review",
            "wall_s": 5.0,
        }
        assert slot_coverage.covers_attempts([row], STABLE) is False


class TestYearBoundaryUTC:
    """Invalid UTC conversions at year boundaries must return False."""

    def test_year_boundary_negative_elapsed(self) -> None:
        """Year 1 time before stable_since yields negative elapsed."""
        row = {
            "id": "t1",
            "attempt": 1,
            "time": "0001-01-01T00:00:00+00:00",
            "lane": "local",
            "job": "code",
            "result": "review",
            "wall_s": 5.0,
        }
        assert slot_coverage.covers_attempts([row], STABLE) is False

    def test_year_boundary_overflow(self) -> None:
        """Year 9999 time exceeds margin but does not raise."""
        row = {
            "id": "t1",
            "attempt": 1,
            "time": "9999-12-31T23:59:59+00:00",
            "lane": "local",
            "job": "code",
            "result": "review",
            "wall_s": 5.0,
        }
        assert slot_coverage.covers_attempts([row], STABLE) is True


class TestFractionalWallS:
    """Exact one-second margin with a fractional wall_s."""

    def test_fractional_wall_s_exact_margin(self) -> None:
        """Fractional wall_s with exact wall_s+1 margin passes."""
        wall_s = 5.5
        # wall_s + 1 = 6.5 seconds after stable
        time_val = "2026-01-01T00:00:06.5+00:00"
        row = {
            "id": "t1",
            "attempt": 1,
            "time": time_val,
            "lane": "local",
            "job": "code",
            "result": "review",
            "wall_s": wall_s,
        }
        assert slot_coverage.covers_attempts([row], STABLE) is True

    def test_fractional_wall_s_just_short(self) -> None:
        """Fractional wall_s just under the margin fails."""
        wall_s = 5.5
        time_val = "2026-01-01T00:00:06.4+00:00"
        row = {
            "id": "t1",
            "attempt": 1,
            "time": time_val,
            "lane": "local",
            "job": "code",
            "result": "review",
            "wall_s": wall_s,
        }
        assert slot_coverage.covers_attempts([row], STABLE) is False


class TestPositiveControl:
    """Positive control: valid data returns True."""

    def test_valid_completion_with_nonzero_offset(self) -> None:
        """stable_since with nonzero offset and exact one-second margin."""
        stable = datetime(2025, 12, 31, 19, 0, 0, tzinfo=timezone(timedelta(hours=-5)))
        time_val = "2026-01-01T00:00:06+00:00"
        row = {
            "id": "t1",
            "attempt": 1,
            "time": time_val,
            "lane": "local",
            "job": "code",
            "result": "review",
            "wall_s": 5.0,
        }
        assert slot_coverage.covers_attempts([row], stable) is True

    def test_valid_completion_utc(self) -> None:
        """A standard valid completion returns True."""
        row = {
            "id": "t1",
            "attempt": 1,
            "time": "2026-01-01T00:00:10+00:00",
            "lane": "local",
            "job": "code",
            "result": "review",
            "wall_s": 5.0,
        }
        assert slot_coverage.covers_attempts([row], STABLE) is True
