"""Regression tests for _windows_valid with UTC-aware endpoints.

Pure synthetic data only. No files read or written, no live services.
"""

import dataclasses
import importlib
import sys
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_report = importlib.import_module("slot_report")
from slot_summary import Summary  # noqa: E402

UTC_TZ = UTC
START = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC_TZ)
END = datetime(2026, 1, 1, 1, 0, 0, tzinfo=UTC_TZ)
MIX = {"R1": (30, 27)}


def _make_summary(
    n: int = 4,
    start: datetime | None = None,
    end: datetime | None = None,
    comparable: bool = True,
    completed: int = 30,
    accepted: int = 28,
    first: int = 27,
    hourly: float = 28.0,
    median: float | None = 30.0,
    proxy: float | None = 100.0,
    mix: dict[str, tuple[int, int]] | None = MIX,
    memory: str = "ok",
    chat: str = "ok",
) -> Summary:
    """Build a minimal Summary for testing."""
    if start is None:
        start = START
    if end is None:
        end = END
    return Summary(
        n=n,
        start=start,
        end=end,
        comparable=comparable,
        completed=completed,
        accepted=accepted,
        first=first,
        hourly=hourly,
        median=median,
        proxy=proxy,
        mix=mix,
        memory=memory,
        chat=chat,
    )


def test_zero_length_previous_window_returns_more_data() -> None:
    """Zero-length previous window is rejected as more-data."""
    baseline = _make_summary(n=4)
    previous = _make_summary(n=4, start=START, end=START)
    trial_start = END
    trial = _make_summary(n=5, start=trial_start, end=trial_start + timedelta(hours=1))
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result == "more-data"


def test_zero_length_trial_window_returns_more_data() -> None:
    """Zero-length trial window is rejected as more-data."""
    baseline = _make_summary(n=4)
    previous = _make_summary(n=4)
    trial = _make_summary(n=5, start=END, end=END)
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result == "more-data"


def test_reversed_equal_windows_returns_more_data() -> None:
    """Reversed chronological order (previous.end > trial.start) is more-data."""
    baseline = _make_summary(n=4)
    previous = _make_summary(n=4, start=END, end=END + timedelta(hours=1))
    trial = _make_summary(n=5, start=START, end=END)
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result == "more-data"


def test_mixed_naive_endpoints_returns_more_data() -> None:
    """Mixed naive and aware endpoints are rejected as more-data."""
    baseline = _make_summary(n=4)
    naive_start = datetime(2026, 1, 1, 0, 0, 0)
    naive_end = datetime(2026, 1, 1, 1, 0, 0)
    previous = _make_summary(n=4, start=naive_start, end=naive_end)
    trial = _make_summary(n=5)
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result == "more-data"


def test_overlap_by_one_microsecond_returns_more_data() -> None:
    """Overlap by one microsecond means trial.start < previous.end."""
    baseline = _make_summary(n=4)
    overlap = timedelta(microseconds=1)
    previous = _make_summary(n=4)
    trial_start = END - overlap
    trial = _make_summary(n=5, start=trial_start, end=trial_start + timedelta(hours=1))
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result == "more-data"


def test_durations_differ_by_one_microsecond_returns_more_data() -> None:
    """Durations that differ by one microsecond are rejected."""
    baseline = _make_summary(n=4)
    previous = _make_summary(n=4)
    trial = _make_summary(n=5, start=END, end=END + timedelta(hours=1, microseconds=1))
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result == "more-data"


def test_valid_equal_durations_different_utc_offsets_passes() -> None:
    """Equal durations at different UTC offsets in chronological order pass."""
    tz_plus5 = timezone(timedelta(hours=5))
    tz_minus5 = timezone(timedelta(hours=-5))

    # previous: 5:00-6:00 UTC+5 => 0:00-1:00 UTC
    start_plus = datetime(2026, 1, 1, 5, 0, 0, tzinfo=tz_plus5)
    end_plus = datetime(2026, 1, 1, 6, 0, 0, tzinfo=tz_plus5)
    # trial: 6:00-7:00 UTC-5 => 11:00-12:00 UTC (same 1h duration, after prev)
    start_minus = datetime(2026, 1, 1, 6, 0, 0, tzinfo=tz_minus5)
    end_minus = datetime(2026, 1, 1, 7, 0, 0, tzinfo=tz_minus5)

    baseline = _make_summary(n=4, start=start_plus, end=end_plus)
    previous = _make_summary(n=4, start=start_plus, end=end_plus)
    trial = _make_summary(n=5, start=start_minus, end=end_minus)
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result != "more-data"


def test_positive_control_passes() -> None:
    """One-hour UTC windows with equal duration, chronological order pass."""
    baseline = Summary(
        n=4,
        start=START,
        end=END,
        comparable=True,
        completed=30,
        accepted=28,
        first=27,
        hourly=28.0,
        median=30.0,
        proxy=100.0,
        mix=MIX,
        memory="ok",
        chat="ok",
    )
    previous = baseline
    trial = dataclasses.replace(
        previous,
        n=5,
        start=END,
        end=END + timedelta(hours=1),
        proxy=125.0,
        hourly=35.0,
    )
    result = slot_report.compare_step(baseline, previous, trial, matched=True)
    assert result == "pass"


def test_parametrized_adjacent_windows() -> None:
    """Parametrized edge cases for adjacent UTC windows."""

    @dataclasses.dataclass
    class Case:
        prev_start: datetime
        prev_end: datetime
        trial_start: datetime
        trial_end: datetime
        expected: str

    cases: list[Case] = [
        Case(START, START, START, START + timedelta(hours=1), "more-data"),
        Case(START + timedelta(hours=1), START, START, START + timedelta(hours=1), "more-data"),
        Case(
            START,
            START + timedelta(days=200000),
            START + timedelta(days=200000),
            START + timedelta(days=200000, microseconds=1),
            "more-data",
        ),
        Case(
            START,
            START + timedelta(microseconds=1),
            START + timedelta(microseconds=1),
            START + timedelta(microseconds=2),
            "pass",
        ),
    ]
    tz5 = timezone(timedelta(hours=5))
    tzm5 = timezone(timedelta(hours=-5))
    cases.append(
        Case(
            datetime(2026, 1, 1, 5, tzinfo=tz5),
            datetime(2026, 1, 1, 6, tzinfo=tz5),
            datetime(2026, 1, 1, 7, tzinfo=tzm5),
            datetime(2026, 1, 1, 8, tzinfo=tzm5),
            "pass",
        )
    )
    for i, c in enumerate(cases):
        bl = _make_summary(
            n=4,
            start=c.prev_start,
            end=c.prev_end,
            comparable=True,
            completed=30,
            accepted=28,
            first=27,
            hourly=28.0,
            median=30.0,
            proxy=100.0,
            mix=MIX,
            memory="ok",
            chat="ok",
        )
        prev = _make_summary(
            n=4,
            start=c.prev_start,
            end=c.prev_end,
            comparable=True,
            completed=30,
            accepted=28,
            first=27,
            hourly=28.0,
            median=30.0,
            proxy=100.0,
            mix=MIX,
            memory="ok",
            chat="ok",
        )
        tr = _make_summary(
            n=5,
            start=c.trial_start,
            end=c.trial_end,
            comparable=True,
            completed=30,
            accepted=28,
            first=27,
            hourly=35.0,
            median=30.0,
            proxy=125.0,
            mix=MIX,
            memory="ok",
            chat="ok",
        )
        result = slot_report.compare_step(bl, prev, tr, matched=True)
        assert result == c.expected, f"Case {i}: got {result}"
