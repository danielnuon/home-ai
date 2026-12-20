"""Tests for the autonomous function in planner_replay.

Validates the 72-hour window check with five validated requests,
session overlap detection, and edge cases around boundaries.
"""

import importlib
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
planner_replay = importlib.import_module("planner_replay")


# Helper to create timezone-aware datetimes
def _dt(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    """Return a UTC datetime for the given components."""
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def _make_request(
    requested: datetime,
    merged: datetime,
    installed: datetime,
    validated: datetime,
    complete_log: bool = True,
) -> tuple[datetime, datetime, datetime, datetime, bool]:
    """Build a request tuple for testing."""
    return (requested, merged, installed, validated, complete_log)


# Base window: 72 hours starting at 2026-01-01T00:00:00Z
BASE_START = _dt(2026, 1, 1)
BASE_END = _dt(2026, 1, 4)  # exactly 72 hours later


class TestBasicValidWindow:
    """A valid 72-hour window with five qualifying requests."""

    def test_five_requests_pass(self) -> None:
        """Five requests with correct lifecycle ordering return True."""
        requests = {
            f"req-{i}": _make_request(
                requested=_dt(2026, 1, 1, i * 2),
                merged=_dt(2026, 1, 1, i * 2 + 1),
                installed=_dt(2026, 1, 1, i * 2 + 2),
                validated=_dt(2026, 1, 1, i * 2 + 3),
            )
            for i in range(5)
        }
        assert planner_replay.autonomous(BASE_START, BASE_END, [], requests) is True

    def test_boundary_start_inclusive(self) -> None:
        """A request at exactly start is included."""
        requests = {
            "req-1": _make_request(
                requested=BASE_START,
                merged=BASE_START + timedelta(hours=1),
                installed=BASE_START + timedelta(hours=2),
                validated=BASE_START + timedelta(hours=3),
            ),
            "req-2": _make_request(
                requested=BASE_START + timedelta(hours=1),
                merged=BASE_START + timedelta(hours=2),
                installed=BASE_START + timedelta(hours=3),
                validated=BASE_START + timedelta(hours=4),
            ),
            "req-3": _make_request(
                requested=BASE_START + timedelta(hours=2),
                merged=BASE_START + timedelta(hours=3),
                installed=BASE_START + timedelta(hours=4),
                validated=BASE_START + timedelta(hours=5),
            ),
            "req-4": _make_request(
                requested=BASE_START + timedelta(hours=3),
                merged=BASE_START + timedelta(hours=4),
                installed=BASE_START + timedelta(hours=5),
                validated=BASE_START + timedelta(hours=6),
            ),
            "req-5": _make_request(
                requested=BASE_START + timedelta(hours=4),
                merged=BASE_START + timedelta(hours=5),
                installed=BASE_START + timedelta(hours=6),
                validated=BASE_START + timedelta(hours=7),
            ),
        }
        assert planner_replay.autonomous(BASE_START, BASE_END, [], requests) is True

    def test_boundary_end_exclusive(self) -> None:
        """A request validated at exactly end is excluded."""
        requests = {
            "req-1": _make_request(
                requested=BASE_START,
                merged=BASE_START + timedelta(hours=1),
                installed=BASE_START + timedelta(hours=2),
                validated=BASE_END,  # exactly at end -> excluded
            ),
            "req-2": _make_request(
                requested=BASE_START + timedelta(hours=1),
                merged=BASE_START + timedelta(hours=2),
                installed=BASE_START + timedelta(hours=3),
                validated=BASE_END - timedelta(hours=1),
            ),
            "req-3": _make_request(
                requested=BASE_START + timedelta(hours=2),
                merged=BASE_START + timedelta(hours=3),
                installed=BASE_START + timedelta(hours=4),
                validated=BASE_END - timedelta(hours=2),
            ),
            "req-4": _make_request(
                requested=BASE_START + timedelta(hours=3),
                merged=BASE_START + timedelta(hours=4),
                installed=BASE_START + timedelta(hours=5),
                validated=BASE_END - timedelta(hours=3),
            ),
            "req-5": _make_request(
                requested=BASE_START + timedelta(hours=4),
                merged=BASE_START + timedelta(hours=5),
                installed=BASE_START + timedelta(hours=6),
                validated=BASE_END - timedelta(hours=4),
            ),
            "req-6": _make_request(
                requested=BASE_START + timedelta(hours=5),
                merged=BASE_START + timedelta(hours=6),
                installed=BASE_START + timedelta(hours=7),
                validated=BASE_END - timedelta(hours=5),
            ),
        }
        # req-1 is excluded (validated == end), but req-2..6 qualify
        assert planner_replay.autonomous(BASE_START, BASE_END, [], requests) is True


class TestSessionOverlap:
    """Session overlap detection within the window."""

    def test_overlapping_sessions_return_false(self) -> None:
        """Two overlapping sessions within the window return False."""
        sessions = [
            (BASE_START + timedelta(hours=1), BASE_START + timedelta(hours=10)),
            (BASE_START + timedelta(hours=5), BASE_START + timedelta(hours=15)),
        ]
        requests = {
            f"req-{i}": _make_request(
                requested=BASE_START + timedelta(hours=i),
                merged=BASE_START + timedelta(hours=i + 1),
                installed=BASE_START + timedelta(hours=i + 2),
                validated=BASE_START + timedelta(hours=i + 3),
            )
            for i in range(5)
        }
        assert planner_replay.autonomous(BASE_START, BASE_END, sessions, requests) is False

    def test_sessions_overlapping_window_return_false(self) -> None:
        """Sessions overlapping the window return False."""
        sessions = [
            (BASE_START + timedelta(hours=1), BASE_START + timedelta(hours=10)),
            (BASE_START + timedelta(hours=20), BASE_START + timedelta(hours=30)),
        ]
        requests = {
            f"req-{i}": _make_request(
                requested=BASE_START + timedelta(hours=i),
                merged=BASE_START + timedelta(hours=i + 1),
                installed=BASE_START + timedelta(hours=i + 2),
                validated=BASE_START + timedelta(hours=i + 3),
            )
            for i in range(5)
        }
        assert planner_replay.autonomous(BASE_START, BASE_END, sessions, requests) is False

    def test_zero_length_sessions_no_overlap(self) -> None:
        """Zero-length sessions (start == end) do not overlap."""
        sessions = [
            (BASE_START + timedelta(hours=1), BASE_START + timedelta(hours=1)),
            (BASE_START + timedelta(hours=1), BASE_START + timedelta(hours=1)),
        ]
        requests = {
            f"req-{i}": _make_request(
                requested=BASE_START + timedelta(hours=i),
                merged=BASE_START + timedelta(hours=i + 1),
                installed=BASE_START + timedelta(hours=i + 2),
                validated=BASE_START + timedelta(hours=i + 3),
            )
            for i in range(5)
        }
        assert planner_replay.autonomous(BASE_START, BASE_END, sessions, requests) is True

    def test_session_before_window_no_overlap(self) -> None:
        """A session entirely before the window does not overlap."""
        sessions = [
            (BASE_START - timedelta(hours=10), BASE_START - timedelta(hours=1)),
        ]
        requests = {
            f"req-{i}": _make_request(
                requested=BASE_START + timedelta(hours=i),
                merged=BASE_START + timedelta(hours=i + 1),
                installed=BASE_START + timedelta(hours=i + 2),
                validated=BASE_START + timedelta(hours=i + 3),
            )
            for i in range(5)
        }
        assert planner_replay.autonomous(BASE_START, BASE_END, sessions, requests) is True

    def test_session_after_window_no_overlap(self) -> None:
        """A session entirely after the window does not overlap."""
        sessions = [
            (BASE_END + timedelta(hours=1), BASE_END + timedelta(hours=10)),
        ]
        requests = {
            f"req-{i}": _make_request(
                requested=BASE_START + timedelta(hours=i),
                merged=BASE_START + timedelta(hours=i + 1),
                installed=BASE_START + timedelta(hours=i + 2),
                validated=BASE_START + timedelta(hours=i + 3),
            )
            for i in range(5)
        }
        assert planner_replay.autonomous(BASE_START, BASE_END, sessions, requests) is True

    def test_session_spanning_entire_window(self) -> None:
        """A session spanning the entire window with five valid requests returns False."""
        sessions = [
            (BASE_START, BASE_END),
        ]
        requests = {
            f"req-{i}": _make_request(
                requested=BASE_START + timedelta(hours=i),
                merged=BASE_START + timedelta(hours=i + 1),
                installed=BASE_START + timedelta(hours=i + 2),
                validated=BASE_START + timedelta(hours=i + 3),
            )
            for i in range(5)
        }
        assert planner_replay.autonomous(BASE_START, BASE_END, sessions, requests) is False

    def test_reversed_session_raises(self) -> None:
        """A reversed session (start > end) raises ValueError."""
        sessions = [
            (BASE_START + timedelta(hours=10), BASE_START + timedelta(hours=1)),
        ]
        requests = {
            f"req-{i}": _make_request(
                requested=BASE_START + timedelta(hours=i),
                merged=BASE_START + timedelta(hours=i + 1),
                installed=BASE_START + timedelta(hours=i + 2),
                validated=BASE_START + timedelta(hours=i + 3),
            )
            for i in range(5)
        }
        with pytest.raises(ValueError, match="Reversed"):
            planner_replay.autonomous(BASE_START, BASE_END, sessions, requests)


class TestWindowLength:
    """Window must be exactly 72 hours."""

    def test_window_too_short_raises(self) -> None:
        """A window shorter than 72 hours raises ValueError."""
        end = BASE_START + timedelta(hours=71)
        requests = {
            f"req-{i}": _make_request(
                requested=BASE_START + timedelta(hours=i),
                merged=BASE_START + timedelta(hours=i + 1),
                installed=BASE_START + timedelta(hours=i + 2),
                validated=BASE_START + timedelta(hours=i + 3),
            )
            for i in range(5)
        }
        with pytest.raises(ValueError, match="72 hours"):
            planner_replay.autonomous(BASE_START, end, [], requests)

    def test_window_too_long_raises(self) -> None:
        """A window longer than 72 hours raises ValueError."""
        end = BASE_START + timedelta(hours=73)
        requests = {
            f"req-{i}": _make_request(
                requested=BASE_START + timedelta(hours=i),
                merged=BASE_START + timedelta(hours=i + 1),
                installed=BASE_START + timedelta(hours=i + 2),
                validated=BASE_START + timedelta(hours=i + 3),
            )
            for i in range(5)
        }
        with pytest.raises(ValueError, match="72 hours"):
            planner_replay.autonomous(BASE_START, end, [], requests)


class TestNaiveTimestamps:
    """Naive datetimes must raise ValueError."""

    def test_naive_start_raises(self) -> None:
        """A naive start datetime raises ValueError."""
        naive_start = datetime(2026, 1, 1)
        requests = {
            f"req-{i}": _make_request(
                requested=BASE_START + timedelta(hours=i),
                merged=BASE_START + timedelta(hours=i + 1),
                installed=BASE_START + timedelta(hours=i + 2),
                validated=BASE_START + timedelta(hours=i + 3),
            )
            for i in range(5)
        }
        with pytest.raises(ValueError, match="timezone-aware"):
            planner_replay.autonomous(naive_start, BASE_END, [], requests)

    def test_naive_end_raises(self) -> None:
        """A naive end datetime raises ValueError."""
        naive_end = datetime(2026, 1, 4)
        requests = {
            f"req-{i}": _make_request(
                requested=BASE_START + timedelta(hours=i),
                merged=BASE_START + timedelta(hours=i + 1),
                installed=BASE_START + timedelta(hours=i + 2),
                validated=BASE_START + timedelta(hours=i + 3),
            )
            for i in range(5)
        }
        with pytest.raises(ValueError, match="timezone-aware"):
            planner_replay.autonomous(BASE_START, naive_end, [], requests)

    def test_naive_request_datetime_raises(self) -> None:
        """A naive datetime in a request raises ValueError."""
        requests = {
            "req-1": _make_request(
                requested=datetime(2026, 1, 1),  # naive
                merged=BASE_START + timedelta(hours=1),
                installed=BASE_START + timedelta(hours=2),
                validated=BASE_START + timedelta(hours=3),
            ),
            "req-2": _make_request(
                requested=BASE_START + timedelta(hours=1),
                merged=BASE_START + timedelta(hours=2),
                installed=BASE_START + timedelta(hours=3),
                validated=BASE_START + timedelta(hours=4),
            ),
            "req-3": _make_request(
                requested=BASE_START + timedelta(hours=2),
                merged=BASE_START + timedelta(hours=3),
                installed=BASE_START + timedelta(hours=4),
                validated=BASE_START + timedelta(hours=5),
            ),
            "req-4": _make_request(
                requested=BASE_START + timedelta(hours=3),
                merged=BASE_START + timedelta(hours=4),
                installed=BASE_START + timedelta(hours=5),
                validated=BASE_START + timedelta(hours=6),
            ),
            "req-5": _make_request(
                requested=BASE_START + timedelta(hours=4),
                merged=BASE_START + timedelta(hours=5),
                installed=BASE_START + timedelta(hours=6),
                validated=BASE_START + timedelta(hours=7),
            ),
        }
        with pytest.raises(ValueError, match="timezone-aware"):
            planner_replay.autonomous(BASE_START, BASE_END, [], requests)


class TestRequestValidation:
    """Request lifecycle ordering and complete_log checks."""

    def test_wrong_event_order_excluded(self) -> None:
        """A request with wrong event order is excluded (not qualifying)."""
        requests = {
            "req-1": _make_request(
                requested=BASE_START + timedelta(hours=1),
                merged=BASE_START + timedelta(hours=2),
                installed=BASE_START + timedelta(hours=3),
                validated=BASE_START + timedelta(hours=4),
            ),
            "req-2": _make_request(
                requested=BASE_START + timedelta(hours=2),
                merged=BASE_START + timedelta(hours=3),
                installed=BASE_START + timedelta(hours=4),
                validated=BASE_START + timedelta(hours=5),
            ),
            "req-3": _make_request(
                requested=BASE_START + timedelta(hours=3),
                merged=BASE_START + timedelta(hours=4),
                installed=BASE_START + timedelta(hours=5),
                validated=BASE_START + timedelta(hours=6),
            ),
            "req-4": _make_request(
                requested=BASE_START + timedelta(hours=4),
                merged=BASE_START + timedelta(hours=5),
                installed=BASE_START + timedelta(hours=6),
                validated=BASE_START + timedelta(hours=7),
            ),
            # Wrong order: merged before requested
            "req-5": _make_request(
                requested=BASE_START + timedelta(hours=5),
                merged=BASE_START + timedelta(hours=4),
                installed=BASE_START + timedelta(hours=6),
                validated=BASE_START + timedelta(hours=7),
            ),
        }
        # Only 4 qualifying requests (req-5 is excluded due to wrong order)
        assert planner_replay.autonomous(BASE_START, BASE_END, [], requests) is False

    def test_missing_log_excludes_request(self) -> None:
        """A request with complete_log=False is excluded."""
        requests = {
            "req-1": _make_request(
                requested=BASE_START + timedelta(hours=1),
                merged=BASE_START + timedelta(hours=2),
                installed=BASE_START + timedelta(hours=3),
                validated=BASE_START + timedelta(hours=4),
                complete_log=False,
            ),
            "req-2": _make_request(
                requested=BASE_START + timedelta(hours=2),
                merged=BASE_START + timedelta(hours=3),
                installed=BASE_START + timedelta(hours=4),
                validated=BASE_START + timedelta(hours=5),
            ),
            "req-3": _make_request(
                requested=BASE_START + timedelta(hours=3),
                merged=BASE_START + timedelta(hours=4),
                installed=BASE_START + timedelta(hours=5),
                validated=BASE_START + timedelta(hours=6),
            ),
            "req-4": _make_request(
                requested=BASE_START + timedelta(hours=4),
                merged=BASE_START + timedelta(hours=5),
                installed=BASE_START + timedelta(hours=6),
                validated=BASE_START + timedelta(hours=7),
            ),
            "req-5": _make_request(
                requested=BASE_START + timedelta(hours=5),
                merged=BASE_START + timedelta(hours=6),
                installed=BASE_START + timedelta(hours=7),
                validated=BASE_START + timedelta(hours=8),
            ),
        }
        # Only 4 qualifying (req-1 has complete_log=False)
        assert planner_replay.autonomous(BASE_START, BASE_END, [], requests) is False

    def test_fifth_request_outside_window(self) -> None:
        """The fifth request validated at end is excluded, leaving only 4."""
        requests = {
            "req-1": _make_request(
                requested=BASE_START,
                merged=BASE_START + timedelta(hours=1),
                installed=BASE_START + timedelta(hours=2),
                validated=BASE_START + timedelta(hours=3),
            ),
            "req-2": _make_request(
                requested=BASE_START + timedelta(hours=1),
                merged=BASE_START + timedelta(hours=2),
                installed=BASE_START + timedelta(hours=3),
                validated=BASE_START + timedelta(hours=4),
            ),
            "req-3": _make_request(
                requested=BASE_START + timedelta(hours=2),
                merged=BASE_START + timedelta(hours=3),
                installed=BASE_START + timedelta(hours=4),
                validated=BASE_START + timedelta(hours=5),
            ),
            "req-4": _make_request(
                requested=BASE_START + timedelta(hours=3),
                merged=BASE_START + timedelta(hours=4),
                installed=BASE_START + timedelta(hours=5),
                validated=BASE_START + timedelta(hours=6),
            ),
            # Fifth request: validated exactly at end -> excluded
            "req-5": _make_request(
                requested=BASE_START + timedelta(hours=4),
                merged=BASE_START + timedelta(hours=5),
                installed=BASE_START + timedelta(hours=6),
                validated=BASE_END,
            ),
        }
        assert planner_replay.autonomous(BASE_START, BASE_END, [], requests) is False

    def test_exact_fifth_within_window_passes(self) -> None:
        """The fifth request validated just before end qualifies."""
        requests = {
            "req-1": _make_request(
                requested=BASE_START,
                merged=BASE_START + timedelta(hours=1),
                installed=BASE_START + timedelta(hours=2),
                validated=BASE_START + timedelta(hours=3),
            ),
            "req-2": _make_request(
                requested=BASE_START + timedelta(hours=1),
                merged=BASE_START + timedelta(hours=2),
                installed=BASE_START + timedelta(hours=3),
                validated=BASE_START + timedelta(hours=4),
            ),
            "req-3": _make_request(
                requested=BASE_START + timedelta(hours=2),
                merged=BASE_START + timedelta(hours=3),
                installed=BASE_START + timedelta(hours=4),
                validated=BASE_START + timedelta(hours=5),
            ),
            "req-4": _make_request(
                requested=BASE_START + timedelta(hours=3),
                merged=BASE_START + timedelta(hours=4),
                installed=BASE_START + timedelta(hours=5),
                validated=BASE_START + timedelta(hours=6),
            ),
            # Fifth request: validated just before end -> qualifies
            "req-5": _make_request(
                requested=BASE_START + timedelta(hours=4),
                merged=BASE_START + timedelta(hours=5),
                installed=BASE_START + timedelta(hours=6),
                validated=BASE_END - timedelta(seconds=1),
            ),
        }
        assert planner_replay.autonomous(BASE_START, BASE_END, [], requests) is True

    def test_blank_request_id_excluded(self) -> None:
        """Blank request ids are excluded from the count."""
        requests = {
            "": _make_request(
                requested=BASE_START,
                merged=BASE_START + timedelta(hours=1),
                installed=BASE_START + timedelta(hours=2),
                validated=BASE_START + timedelta(hours=3),
            ),
            "req-1": _make_request(
                requested=BASE_START + timedelta(hours=1),
                merged=BASE_START + timedelta(hours=2),
                installed=BASE_START + timedelta(hours=3),
                validated=BASE_START + timedelta(hours=4),
            ),
            "req-2": _make_request(
                requested=BASE_START + timedelta(hours=2),
                merged=BASE_START + timedelta(hours=3),
                installed=BASE_START + timedelta(hours=4),
                validated=BASE_START + timedelta(hours=5),
            ),
            "req-3": _make_request(
                requested=BASE_START + timedelta(hours=3),
                merged=BASE_START + timedelta(hours=4),
                installed=BASE_START + timedelta(hours=5),
                validated=BASE_START + timedelta(hours=6),
            ),
            "req-4": _make_request(
                requested=BASE_START + timedelta(hours=4),
                merged=BASE_START + timedelta(hours=5),
                installed=BASE_START + timedelta(hours=6),
                validated=BASE_START + timedelta(hours=7),
            ),
        }
        # Only 4 qualifying (blank id excluded)
        assert planner_replay.autonomous(BASE_START, BASE_END, [], requests) is False

    def test_request_before_window_start_excluded(self) -> None:
        """A request requested before start is excluded."""
        requests = {
            "req-1": _make_request(
                requested=BASE_START - timedelta(hours=1),
                merged=BASE_START,
                installed=BASE_START + timedelta(hours=1),
                validated=BASE_START + timedelta(hours=2),
            ),
            "req-2": _make_request(
                requested=BASE_START + timedelta(hours=1),
                merged=BASE_START + timedelta(hours=2),
                installed=BASE_START + timedelta(hours=3),
                validated=BASE_START + timedelta(hours=4),
            ),
            "req-3": _make_request(
                requested=BASE_START + timedelta(hours=2),
                merged=BASE_START + timedelta(hours=3),
                installed=BASE_START + timedelta(hours=4),
                validated=BASE_START + timedelta(hours=5),
            ),
            "req-4": _make_request(
                requested=BASE_START + timedelta(hours=3),
                merged=BASE_START + timedelta(hours=4),
                installed=BASE_START + timedelta(hours=5),
                validated=BASE_START + timedelta(hours=6),
            ),
            "req-5": _make_request(
                requested=BASE_START + timedelta(hours=4),
                merged=BASE_START + timedelta(hours=5),
                installed=BASE_START + timedelta(hours=6),
                validated=BASE_START + timedelta(hours=7),
            ),
        }
        # req-1 excluded (requested < start), only 4 qualify
        assert planner_replay.autonomous(BASE_START, BASE_END, [], requests) is False


class TestDifferentTimezones:
    """Different timezone offsets should be converted to UTC."""

    def test_non_utc_timezone_converted(self) -> None:
        """Requests with non-UTC timezones are converted to UTC."""
        from datetime import timezone

        offset = timezone(timedelta(hours=5))
        requests = {
            f"req-{i}": _make_request(
                requested=datetime(2026, 1, 1, 5, tzinfo=offset),
                merged=datetime(2026, 1, 1, 6, tzinfo=offset),
                installed=datetime(2026, 1, 1, 7, tzinfo=offset),
                validated=datetime(2026, 1, 1, 8, tzinfo=offset),
            )
            for i in range(5)
        }
        # 05:00+05:00 = 00:00 UTC, so these map to the window
        assert planner_replay.autonomous(BASE_START, BASE_END, [], requests) is True


class TestTimestampValidation:
    """Validate that timestamps are checked before id/log filtering."""

    def test_complete_log_int_one_excluded(self) -> None:
        """complete_log=1 (not True) is excluded, leaving only 4 qualifying."""
        requests = {
            f"req-{i}": _make_request(
                requested=BASE_START + timedelta(hours=i),
                merged=BASE_START + timedelta(hours=i + 1),
                installed=BASE_START + timedelta(hours=i + 2),
                validated=BASE_START + timedelta(hours=i + 3),
            )
            for i in range(4)
        }
        # req-4 has complete_log=1 (int, not bool True)
        requests["req-4"] = _make_request(
            requested=BASE_START + timedelta(hours=4),
            merged=BASE_START + timedelta(hours=5),
            installed=BASE_START + timedelta(hours=6),
            validated=BASE_START + timedelta(hours=7),
            complete_log=1,
        )
        # Only 4 qualify because req-4 has complete_log=1, not True
        assert planner_replay.autonomous(BASE_START, BASE_END, [], requests) is False

    def test_naive_time_on_incomplete_record_raises(self) -> None:
        """A naive datetime on an incomplete record raises ValueError."""
        naive_dt = datetime(2026, 1, 1, 1)
        requests = {
            "req-1": _make_request(
                requested=BASE_START,
                merged=BASE_START + timedelta(hours=1),
                installed=BASE_START + timedelta(hours=2),
                validated=BASE_START + timedelta(hours=3),
            ),
            "req-2": _make_request(
                requested=BASE_START + timedelta(hours=1),
                merged=BASE_START + timedelta(hours=2),
                installed=BASE_START + timedelta(hours=3),
                validated=BASE_START + timedelta(hours=4),
            ),
            "req-3": _make_request(
                requested=BASE_START + timedelta(hours=2),
                merged=BASE_START + timedelta(hours=3),
                installed=BASE_START + timedelta(hours=4),
                validated=BASE_START + timedelta(hours=5),
            ),
            "req-4": _make_request(
                requested=BASE_START + timedelta(hours=3),
                merged=BASE_START + timedelta(hours=4),
                installed=BASE_START + timedelta(hours=5),
                validated=BASE_START + timedelta(hours=6),
            ),
            # Incomplete record with naive datetime
            "req-5": _make_request(
                requested=naive_dt,
                merged=BASE_START + timedelta(hours=5),
                installed=BASE_START + timedelta(hours=6),
                validated=BASE_START + timedelta(hours=7),
                complete_log=False,
            ),
        }
        with pytest.raises(ValueError, match="timezone-aware"):
            planner_replay.autonomous(BASE_START, BASE_END, [], requests)

    def test_naive_time_on_blank_id_record_raises(self) -> None:
        """A naive datetime on a blank-id record raises ValueError."""
        naive_dt = datetime(2026, 1, 1, 1)
        requests = {
            "req-1": _make_request(
                requested=BASE_START,
                merged=BASE_START + timedelta(hours=1),
                installed=BASE_START + timedelta(hours=2),
                validated=BASE_START + timedelta(hours=3),
            ),
            "req-2": _make_request(
                requested=BASE_START + timedelta(hours=1),
                merged=BASE_START + timedelta(hours=2),
                installed=BASE_START + timedelta(hours=3),
                validated=BASE_START + timedelta(hours=4),
            ),
            "req-3": _make_request(
                requested=BASE_START + timedelta(hours=2),
                merged=BASE_START + timedelta(hours=3),
                installed=BASE_START + timedelta(hours=4),
                validated=BASE_START + timedelta(hours=5),
            ),
            "req-4": _make_request(
                requested=BASE_START + timedelta(hours=3),
                merged=BASE_START + timedelta(hours=4),
                installed=BASE_START + timedelta(hours=5),
                validated=BASE_START + timedelta(hours=6),
            ),
            # Blank id with naive datetime
            "": _make_request(
                requested=naive_dt,
                merged=BASE_START + timedelta(hours=4),
                installed=BASE_START + timedelta(hours=5),
                validated=BASE_START + timedelta(hours=6),
            ),
        }
        with pytest.raises(ValueError, match="timezone-aware"):
            planner_replay.autonomous(BASE_START, BASE_END, [], requests)
