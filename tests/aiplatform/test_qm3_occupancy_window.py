"""Tests for metrics_report.week_report occupancy window function."""

import importlib
import sys
from datetime import UTC, datetime, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
metrics_report = importlib.import_module("metrics_report")
week_report = metrics_report.week_report

UTC = UTC


def _sample(time: str, running: int = 0, ready: int = 0, eligible: int = 0) -> dict[str, object]:
    """Return a valid occupancy sample row."""
    return {"time": time, "running": running, "ready": ready, "eligible": eligible}


def _naive_dt(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    """Return a naive datetime for testing rejection."""
    return datetime(year, month, day, hour, minute)


def _aware_dt(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    """Return a UTC-aware datetime."""
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


class TestNaiveAndOrder:
    """Reject naive datetimes and now-before-started."""

    def test_naive_started_raises(self) -> None:
        """Naive started raises ValueError."""
        with pytest.raises(ValueError, match="timezone-aware"):
            week_report([], started=_naive_dt(2026, 1, 1), now=_aware_dt(2026, 1, 8))

    def test_naive_now_raises(self) -> None:
        """Naive now raises ValueError."""
        with pytest.raises(ValueError, match="timezone-aware"):
            week_report([], started=_aware_dt(2026, 1, 1), now=_naive_dt(2026, 1, 8))

    def test_now_before_started_raises(self) -> None:
        """Now before started raises ValueError."""
        with pytest.raises(ValueError, match="before started"):
            week_report([], started=_aware_dt(2026, 1, 8), now=_aware_dt(2026, 1, 1))


class TestExactSevenDayWindow:
    """Exactly seven days, complete window."""

    def test_complete_window_passes_gate(self) -> None:
        """Seven-day window with enough eligible minutes passes."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample(f"2026-01-{d:02d}T12:00:00+00:00", running=1, ready=3, eligible=3)
            for d in range(1, 8)
        ]
        result = week_report(samples, started=started, now=now)
        assert result["complete"] is True
        assert result["passes"] is True
        assert result["active"] == 7
        assert result["busy"] == 7

    def test_complete_window_fails_gate(self) -> None:
        """Seven-day window with too few eligible minutes fails."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample(f"2026-01-{d:02d}T12:00:00+00:00", running=1, ready=0, eligible=0)
            for d in range(1, 8)
        ]
        result = week_report(samples, started=started, now=now)
        assert result["complete"] is True
        assert result["passes"] is False


class TestPriorDay:
    """Samples before the window start are excluded."""

    def test_prior_day_excluded(self) -> None:
        """Samples before window_start are not counted."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2025-12-31T23:59:00+00:00", running=1, ready=3, eligible=3),
            _sample("2026-01-01T00:00:00+00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 1


class TestHalfOpenInterval:
    """Window is [window_start, now)."""

    def test_now_excluded(self) -> None:
        """Sample at exactly now is excluded (half-open)."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-08T00:00:00+00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 0

    def test_window_start_included(self) -> None:
        """Sample at exactly window_start is included."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-01T00:00:00+00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 1


class TestMalformedTimestamps:
    """Malformed timestamps are skipped."""

    def test_malformed_string(self) -> None:
        """Non-ISO timestamp string is skipped."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("not-a-date", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["skipped"] == 1

    def test_missing_time_key(self) -> None:
        """Missing time key is skipped."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            {"running": 1, "ready": 3, "eligible": 3},
        ]
        result = week_report(samples, started=started, now=now)
        assert result["skipped"] == 1

    def test_none_time(self) -> None:
        """None time value is skipped."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample(None, running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["skipped"] == 1

    def test_int_time(self) -> None:
        """Integer time value is skipped."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample(12345, running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["skipped"] == 1


class TestFutureTimestamps:
    """Future timestamps (>= now) are excluded."""

    def test_future_excluded(self) -> None:
        """Timestamp after now is excluded."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-09T00:00:00+00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 0


class TestNaiveTimestamps:
    """Naive timestamp strings are skipped."""

    def test_naive_iso_string_skipped(self) -> None:
        """ISO string without offset is skipped."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["skipped"] == 1


class TestDuplicateMinutes:
    """At most one sample per UTC minute."""

    def test_same_minute_dedup(self) -> None:
        """Two samples in the same minute count as one."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=1, ready=3, eligible=3),
            _sample("2026-01-02T12:00:30+00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 1

    def test_different_minutes_both_count(self) -> None:
        """Samples in different minutes both count."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=1, ready=3, eligible=3),
            _sample("2026-01-02T12:01:00+00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 2


class TestSameOffsetDifferentMinute:
    """Offsets describing the same UTC minute are deduplicated."""

    def test_same_utc_minute_different_offset(self) -> None:
        """+00:00 and +01:00 same UTC minute count once."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=1, ready=3, eligible=3),
            _sample("2026-01-02T13:00:00+01:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 1


class TestBoolAndMissingValues:
    """Bool values for running/ready/eligible are treated as non-int."""

    def test_bool_eligible_skipped(self) -> None:
        """Bool eligible is skipped by gate_report."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=1, ready=3, eligible=True),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["skipped"] == 1
        assert result["active"] == 0

    def test_missing_keys_skipped(self) -> None:
        """Missing running/ready/eligible keys are skipped."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            {"time": "2026-01-02T12:00:00+00:00"},
        ]
        result = week_report(samples, started=started, now=now)
        assert result["skipped"] == 1


class TestZeroActiveMinutes:
    """Zero active minutes: share is 0.0, passes is False."""

    def test_zero_active(self) -> None:
        """All samples have running=0 and ready=0."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=0, ready=0, eligible=0),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 0
        assert result["busy"] == 0
        assert result["share"] == 0.0
        assert result["passes"] is False


class TestTwentyPercentThreshold:
    """20% busy at threshold."""

    def test_exactly_20_percent_passes(self) -> None:
        """Exactly 20% share passes."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        # 5 active minutes, 1 busy (eligible >= 3)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=1, ready=3, eligible=3),
            _sample("2026-01-02T13:00:00+00:00", running=1, ready=0, eligible=0),
            _sample("2026-01-02T14:00:00+00:00", running=1, ready=0, eligible=0),
            _sample("2026-01-02T15:00:00+00:00", running=1, ready=0, eligible=0),
            _sample("2026-01-02T16:00:00+00:00", running=1, ready=0, eligible=0),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 5
        assert result["busy"] == 1
        assert result["share"] == 0.2
        assert result["passes"] is True

    def test_just_below_20_percent_fails(self) -> None:
        """Just below 20% share fails."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        # 5 active minutes, 0 busy
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=1, ready=0, eligible=0),
            _sample("2026-01-02T13:00:00+00:00", running=1, ready=0, eligible=0),
            _sample("2026-01-02T14:00:00+00:00", running=1, ready=0, eligible=0),
            _sample("2026-01-02T15:00:00+00:00", running=1, ready=0, eligible=0),
            _sample("2026-01-02T16:00:00+00:00", running=1, ready=0, eligible=0),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 5
        assert result["busy"] == 0
        assert result["share"] == 0.0
        assert result["passes"] is False


class TestPartialWindow:
    """Incomplete window: passes is always False."""

    def test_partial_window_fails(self) -> None:
        """Less than 7 days: complete is False, passes is False."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 5)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["complete"] is False
        assert result["passes"] is False

    def test_partial_window_with_gate_pass(self) -> None:
        """Even if gate would pass, incomplete window forces passes=False."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 5)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["complete"] is False
        assert result["passes"] is False


class TestNoBurstLane:
    """No enabling a burst lane; this function only reports."""

    def test_no_burst_key_in_result(self) -> None:
        """Result does not contain a burst key."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert "burst" not in result


class TestResultKeys:
    """Result dict has exactly the expected keys."""

    def test_result_keys(self) -> None:
        """Result dict has exactly the expected keys."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        result = week_report([], started=started, now=now)
        expected_keys = {"active", "busy", "share", "passes", "skipped", "complete"}
        assert set(result.keys()) == expected_keys


class TestNoNegativeCounts:
    """Counts are never negative."""

    def test_no_negative_counts(self) -> None:
        """All count fields are non-negative."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        result = week_report([], started=started, now=now)
        for key in ("active", "busy", "skipped"):
            assert result[key] >= 0


class TestEligibleNotGreaterThanReady:
    """eligible <= ready is enforced by week_report."""

    def test_gate_enforces_eligible_le_ready(self) -> None:
        """Valid sample with eligible <= ready passes the gate."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=1, ready=5, eligible=5),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 1
        assert result["busy"] == 1


class TestNegativeCounts:
    """Negative counts are rejected."""

    def test_negative_running_skipped(self) -> None:
        """Negative running is skipped."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=-1, ready=3, eligible=2),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["skipped"] == 1
        assert result["active"] == 0

    def test_negative_ready_skipped(self) -> None:
        """Negative ready is skipped."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=1, ready=-1, eligible=0),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["skipped"] == 1
        assert result["active"] == 0

    def test_negative_eligible_skipped(self) -> None:
        """Negative eligible is skipped."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=1, ready=3, eligible=-1),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["skipped"] == 1
        assert result["active"] == 0


class TestEligibleGreaterThanReady:
    """eligible > ready is rejected."""

    def test_eligible_greater_than_ready_skipped(self) -> None:
        """Eligible > ready is skipped."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=1, ready=3, eligible=5),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["skipped"] == 1
        assert result["active"] == 0


class TestInvalidThenValidSameMinute:
    """Invalid then valid in the same minute."""

    def test_invalid_then_valid_same_minute(self) -> None:
        """Invalid sample then valid sample in same minute: valid counts."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=-1, ready=3, eligible=2),
            _sample("2026-01-02T12:00:30+00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["skipped"] == 1
        assert result["active"] == 1
        assert result["busy"] == 1


class TestDuplicateOffsetTimestamp:
    """Duplicate offset timestamps representing the same instant."""

    def test_duplicate_offset_same_instant(self) -> None:
        """Two samples at same UTC instant with different offsets count once."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=1, ready=3, eligible=3),
            _sample("2026-01-02T13:00:00+01:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 1
        assert result["busy"] == 1
        assert result["skipped"] == 0


class TestEmptySamples:
    """Empty samples with complete window."""

    def test_empty_complete(self) -> None:
        """Empty samples, complete window: all zeros."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        result = week_report([], started=started, now=now)
        assert result["active"] == 0
        assert result["busy"] == 0
        assert result["share"] == 0.0
        assert result["passes"] is False
        assert result["skipped"] == 0
        assert result["complete"] is True


class TestDSTElapsedWeek:
    """DST boundary: elapsed time must use UTC-normalized subtraction."""

    def test_dst_167_hours_incomplete(self) -> None:
        """March 6 18:00 LA to March 13 18:00 LA spans 167 hours: incomplete."""
        la = ZoneInfo("America/Los_Angeles")
        started = datetime(2026, 3, 6, 18, 0, tzinfo=la)
        now = datetime(2026, 3, 13, 18, 0, tzinfo=la)
        samples = [
            _sample("2026-03-13T12:45:00+00:00", running=2, ready=8, eligible=8),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["complete"] is False
        assert result["passes"] is False
        assert result["active"] == 1
        assert result["busy"] == 1

    def test_dst_168_hours_complete(self) -> None:
        """One hour later: 168 hours elapsed, window is complete."""
        la = ZoneInfo("America/Los_Angeles")
        started = datetime(2026, 3, 6, 18, 0, tzinfo=la)
        now = datetime(2026, 3, 13, 19, 0, tzinfo=la)
        samples = [
            _sample("2026-03-13T12:45:00+00:00", running=2, ready=8, eligible=8),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["complete"] is True
        assert result["passes"] is True
        assert result["active"] == 1
        assert result["busy"] == 1


class TestLowerBoundMutation:
    """Lower bound mutation: 7-day window boundary precision."""

    def test_reading_7_days_1_minute_excluded(self) -> None:
        """A reading 7 days and 1 minute old is excluded."""
        # Sampling begun 9 days ago; window_start = max(started, now-7d) = now-7d
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 10)
        # window_start = Jan 3 00:00; 7d1m before now = Jan 2 23:59 < window_start
        samples = [
            _sample("2026-01-02T23:59:00+00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 0
        assert result["skipped"] == 0

    def test_exact_lower_bound_included(self) -> None:
        """Exact lower bound (7 days ago) is included."""
        # Sampling begun 9 days ago; window_start = max(started, now-7d) = now-7d
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 10)
        # window_start = Jan 3 00:00; exactly 7d before now = Jan 3 00:00
        samples = [
            _sample("2026-01-03T00:00:00+00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 1
        assert result["skipped"] == 0


class TestActiveZeroReady:
    """Well-formed active reading with ready=0, eligible=0, running=1."""

    def test_active_zero_ready(self) -> None:
        """Active reading with ready=0, eligible=0, running=1 counts."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=1, ready=0, eligible=0),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 1
        assert result["busy"] == 0
        assert result["share"] == 0.0
        assert result["passes"] is False


class _NoOffsetTzInfo(tzinfo):
    """Synthetic tzinfo whose utcoffset and dst return None."""

    def utcoffset(self, dt):
        return None

    def dst(self, dt):
        return None

    def tzname(self, dt):
        return "NOOFFSET"


class TestNoOffsetTzInfo:
    """Reject timestamps whose tzinfo has a None utcoffset."""

    def test_naive_utcoffset_started_raises(self) -> None:
        """Started with tzinfo whose utcoffset is None raises ValueError."""
        no_offset = _NoOffsetTzInfo()
        started = datetime(2026, 1, 1, tzinfo=no_offset)
        now = _aware_dt(2026, 1, 8)
        with pytest.raises(ValueError, match="timezone-aware"):
            week_report([], started=started, now=now)

    def test_naive_utcoffset_now_raises(self) -> None:
        """Now with tzinfo whose utcoffset is None raises ValueError."""
        no_offset = _NoOffsetTzInfo()
        started = _aware_dt(2026, 1, 1)
        now = datetime(2026, 1, 8, tzinfo=no_offset)
        with pytest.raises(ValueError, match="timezone-aware"):
            week_report([], started=started, now=now)


class TestTenDayLookback:
    """started is ten days before now: window_start = now - 7 days."""

    def test_ten_day_lookback(self) -> None:
        """Ten-day span: window_start is now-7d, not started."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 11)
        samples = [
            _sample("2026-01-05T12:00:00+00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 1
        assert result["skipped"] == 0


class TestSevenDaysOneMinuteOutside:
    """A fully active sample seven days and one minute ago must be outside."""

    def test_seven_days_one_minute_excluded(self) -> None:
        """Sample 7d1m ago is outside the window."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 10)
        # window_start = now - 7d = Jan 3 00:00
        # 7d1m ago = Jan 2 23:59 < window_start
        samples = [
            _sample("2026-01-02T23:59:00+00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 0
        assert result["skipped"] == 0


class TestExactlySevenDaysAgo:
    """A fully active one exactly seven days ago must count."""

    def test_exactly_seven_days_included(self) -> None:
        """Sample exactly 7d ago is at window_start and counts."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 10)
        # window_start = now - 7d = Jan 3 00:00
        samples = [
            _sample("2026-01-03T00:00:00+00:00", running=1, ready=3, eligible=3),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 1
        assert result["skipped"] == 0


class TestInactiveZeroRunning:
    """An inactive zero running minute immediately after is valid."""

    def test_inactive_zero_running(self) -> None:
        """Inactive sample (running=0, ready=0) is valid and skipped stays zero."""
        started = _aware_dt(2026, 1, 1)
        now = _aware_dt(2026, 1, 8)
        samples = [
            _sample("2026-01-02T12:00:00+00:00", running=0, ready=0, eligible=0),
        ]
        result = week_report(samples, started=started, now=now)
        assert result["active"] == 0
        assert result["busy"] == 0
        assert result["skipped"] == 0
        assert result["share"] == 0.0
        assert result["passes"] is False
