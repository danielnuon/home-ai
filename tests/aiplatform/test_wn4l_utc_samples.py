"""Weekly numbers: UTC samples edge cases (wn4l)."""

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import weekly_numbers  # noqa: E402

END = datetime(2026, 1, 12, tzinfo=UTC)
DAY = timedelta(days=1)


def sample(ago: timedelta, eligible: int = 0, **extra: Any) -> dict[str, Any]:
    """One minute of the queue."""
    counts = {"running": 2, "ready": 4, "eligible": eligible}
    return {"time": (END - ago).isoformat()} | counts | extra


def test_overflow_year_is_skipped() -> None:
    """0001-01-01T00:00:00+08:00 overflows to UTC and is skipped."""
    samples = [
        sample(DAY, 3),
        {"time": "0001-01-01T00:00:00+08:00", "running": 1, "ready": 2, "eligible": 1},
        sample(2 * DAY, 3),
    ]
    original = [dict(s) for s in samples]
    figures = weekly_numbers.numbers([], samples, [], END)
    assert figures["occupancy"] is not None
    assert figures["occupancy"]["skipped"] >= 1
    assert figures["occupancy"]["passes"] is False
    assert samples == original


def test_opposite_overflow_year_is_skipped() -> None:
    """9999-12-31T23:59:59-08:00 overflows to UTC and is skipped."""
    samples = [
        sample(DAY, 3),
        {
            "time": "9999-12-31T23:59:59-08:00",
            "running": 1,
            "ready": 2,
            "eligible": 1,
        },
        sample(2 * DAY, 3),
    ]
    original = [dict(s) for s in samples]
    figures = weekly_numbers.numbers([], samples, [], END)
    assert figures["occupancy"] is not None
    assert figures["occupancy"]["skipped"] >= 1
    assert samples == original


def test_malformed_and_naive_are_skipped() -> None:
    """Malformed ISO strings and naive datetimes are skipped."""
    samples = [
        sample(DAY, 3),
        {"time": "not-a-date", "running": 1, "ready": 2, "eligible": 1},
        {"time": "2024-01-01T00:00:00", "running": 1, "ready": 2, "eligible": 1},
        sample(2 * DAY, 3),
    ]
    original = [dict(s) for s in samples]
    figures = weekly_numbers.numbers([], samples, [], END)
    assert figures["occupancy"] is not None
    assert figures["occupancy"]["skipped"] >= 2
    assert samples == original


def test_valid_interleaved_keeps_valid_neighbors() -> None:
    """Valid data interleaved with invalid data keeps valid neighbors."""
    samples = [
        sample(DAY, 3),
        {"time": "bad-time", "running": 1, "ready": 2, "eligible": 1},
        sample(2 * DAY, 3),
        {"time": "2024-01-01T00:00:00", "running": 1, "ready": 2, "eligible": 1},
        sample(3 * DAY, 3),
    ]
    original = [dict(s) for s in samples]
    figures = weekly_numbers.numbers([], samples, [], END)
    assert figures["occupancy"] is not None
    assert figures["occupancy"]["passes"] is False
    assert samples == original


def test_all_invalid_returns_none() -> None:
    """When all samples are invalid, occupancy is None."""
    samples = [
        {"time": "bad-time", "running": 1, "ready": 2, "eligible": 1},
        {"time": "2024-01-01T00:00:00", "running": 1, "ready": 2, "eligible": 1},
    ]
    figures = weekly_numbers.numbers([], samples, [], END)
    assert figures["occupancy"] is None


def test_ordinary_window_still_works() -> None:
    """A normal window without edge cases still works."""
    samples = [sample(DAY, 3), sample(2 * DAY, 3), sample(3 * DAY, 3)]
    figures = weekly_numbers.numbers([], samples, [], END)
    assert figures["occupancy"] is not None
    assert figures["occupancy"]["skipped"] == 0


def test_inputs_unchanged() -> None:
    """The samples list is not mutated by _occupancy."""
    samples = [
        sample(DAY, 3),
        {"time": "0001-01-01T00:00:00+08:00", "running": 1, "ready": 2, "eligible": 1},
        sample(2 * DAY, 3),
    ]
    original = [dict(s) for s in samples]
    weekly_numbers.numbers([], samples, [], END)
    assert samples == original


def test_strict_json() -> None:
    """The full figures dict serialises with allow_nan=False."""
    samples = [
        sample(DAY, 3),
        {"time": "0001-01-01T00:00:00+08:00", "running": 1, "ready": 2, "eligible": 1},
        sample(2 * DAY, 3),
    ]
    figures = weekly_numbers.numbers([], samples, [], END)
    json.dumps(figures, allow_nan=False)
