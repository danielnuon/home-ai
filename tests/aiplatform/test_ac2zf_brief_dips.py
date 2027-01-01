"""Offline tests for busy_window dips in scripts/local-coder/slot_windows.py."""

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_windows = __import__("importlib").import_module("slot_windows")
busy_window = slot_windows.busy_window

BASE = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)


def _ts(dt: datetime) -> str:
    """Format datetime as ISO string."""
    return dt.isoformat()


def _samples(runnings: list[int]) -> list[dict[str, object]]:
    """Build sample list from running counts, 60 s apart, first at start."""
    start = BASE
    return [
        {"time": _ts(start + timedelta(seconds=60 * i)), "running": r}
        for i, r in enumerate(runnings)
    ]


def test_20_samples_one_dip_with_min_share() -> None:
    """20 samples with one 3 inside: True with min_share=0.95, False without."""
    runnings = [4] * 10 + [3] + [4] * 9
    result_with = busy_window(
        _samples(runnings), BASE, BASE + timedelta(seconds=60 * 20), 4, min_share=0.95
    )
    result_without = busy_window(_samples(runnings), BASE, BASE + timedelta(seconds=60 * 20), 4)
    assert result_with is True
    assert result_without is False


def test_19_samples_one_dip_under_share() -> None:
    """19 samples with one 3 inside (18/19 under 0.95): False with 0.95."""
    runnings = [4] * 9 + [3] + [4] * 9
    result = busy_window(
        _samples(runnings), BASE, BASE + timedelta(seconds=60 * 19), 4, min_share=0.95
    )
    assert result is False


def test_40_samples_two_separate_dips() -> None:
    """40 samples with two separate 3s: True with 0.95."""
    runnings = [4] * 10 + [3] + [4] * 10 + [3] + [4] * 18
    result = busy_window(
        _samples(runnings), BASE, BASE + timedelta(seconds=60 * 40), 4, min_share=0.95
    )
    assert result is True


def test_40_samples_two_consecutive_dips() -> None:
    """40 samples with two 3s next to each other: False."""
    runnings = [4] * 10 + [3, 3] + [4] * 28
    result = busy_window(
        _samples(runnings), BASE, BASE + timedelta(seconds=60 * 40), 4, min_share=0.95
    )
    assert result is False


def test_40_samples_one_5_inside() -> None:
    """40 samples with one 5 inside: False with 0.95."""
    runnings = [4] * 10 + [5] + [4] * 29
    result = busy_window(
        _samples(runnings), BASE, BASE + timedelta(seconds=60 * 40), 4, min_share=0.95
    )
    assert result is False


def test_40_samples_one_negative_inside() -> None:
    """40 samples with one -1 inside: False with 0.95."""
    runnings = [4] * 10 + [-1] + [4] * 29
    result = busy_window(
        _samples(runnings), BASE, BASE + timedelta(seconds=60 * 40), 4, min_share=0.95
    )
    assert result is False


def test_dip_as_first_sample() -> None:
    """A dip as the first sample in 40: False with 0.95."""
    runnings = [3] + [4] * 39
    result = busy_window(
        _samples(runnings), BASE, BASE + timedelta(seconds=60 * 40), 4, min_share=0.95
    )
    assert result is False


def test_dip_as_last_sample() -> None:
    """A dip as the last sample in 40: False with 0.95."""
    runnings = [4] * 39 + [3]
    result = busy_window(
        _samples(runnings), BASE, BASE + timedelta(seconds=60 * 40), 4, min_share=0.95
    )
    assert result is False


def test_invalid_min_share_values() -> None:
    """min_share of 0, -0.5, 1.5, True, '0.95', None, NaN on 40 full samples: False."""
    full = [4] * 40
    for val in [0, -0.5, 1.5, True, "0.95", None, float("nan")]:
        result = busy_window(
            _samples(full), BASE, BASE + timedelta(seconds=60 * 40), 4, min_share=val
        )
        assert result is False


def test_min_share_one_on_full_samples() -> None:
    """min_share=1 on 40 full samples: True."""
    full = [4] * 40
    result = busy_window(_samples(full), BASE, BASE + timedelta(seconds=60 * 40), 4, min_share=1)
    assert result is True


def test_dip_with_gap_of_91_seconds() -> None:
    """40 samples with one dip and one gap of 91 seconds: False with 0.95."""
    runnings = [4] * 10 + [3] + [4] * 29
    # Build samples with a gap of 91 seconds between index 10 and 11
    start = BASE
    samples = []
    for i, r in enumerate(runnings):
        if i == 11:
            t = start + timedelta(seconds=60 * 10 + 91)
        else:
            t = start + timedelta(seconds=60 * i)
        samples.append({"time": _ts(t), "running": r})
    end = BASE + timedelta(seconds=60 * 40)
    result = busy_window(samples, start, end, 4, min_share=0.95)
    assert result is False


def test_40_samples_one_zero_dip_with_min_share() -> None:
    """40 samples with one 0 inside: True with min_share=0.95, False without."""
    runnings = [4] * 10 + [0] + [4] * 29
    result_with = busy_window(
        _samples(runnings), BASE, BASE + timedelta(seconds=60 * 40), 4, min_share=0.95
    )
    result_without = busy_window(_samples(runnings), BASE, BASE + timedelta(seconds=60 * 40), 4)
    assert result_with is True
    assert result_without is False
