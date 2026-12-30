"""Tests for measured_hardware clock-format validation in control_center.backends.ops.hardware.

Invalid offsets cannot refresh a hardware sample.
"""

from datetime import datetime


def _measured_hardware(stamp: str):
    """Call measured_hardware by importing at call time."""
    from control_center.backends.ops.hardware import measured_hardware

    payload = {"hardware": {"sampled_at": stamp, "cpu_percent": 0.0}}
    return measured_hardware(payload)


def test_valid_utc_z() -> None:
    """UTC Z timestamp is accepted."""
    stamp = "2026-12-30T04:00:00Z"
    result = _measured_hardware(stamp)
    assert result is not None
    assert result["hardware"]["sampled_at"] == datetime.fromisoformat(stamp)


def test_valid_plus_hhmm() -> None:
    """+HH:MM offset is accepted."""
    stamp = "2026-12-30T04:00:00+01:00"
    result = _measured_hardware(stamp)
    assert result is not None
    assert result["hardware"]["sampled_at"] == datetime.fromisoformat(stamp)


def test_valid_minus_hhmm() -> None:
    """-HH:MM offset is accepted."""
    stamp = "2026-12-30T04:00:00-05:00"
    result = _measured_hardware(stamp)
    assert result is not None
    assert result["hardware"]["sampled_at"] == datetime.fromisoformat(stamp)


def test_valid_fractional_seconds() -> None:
    """Up to 6 decimal places for fractions is accepted."""
    stamp = "2026-12-30T04:00:00.123456Z"
    result = _measured_hardware(stamp)
    assert result is not None
    assert result["hardware"]["sampled_at"] == datetime.fromisoformat(stamp)


def test_valid_zero_cpu() -> None:
    """Zero CPU survives."""
    stamp = "2026-12-30T04:00:00Z"
    result = _measured_hardware(stamp)
    assert result is not None
    assert result["hardware"]["cpu_percent"] == 0.0


def test_invalid_plus_01_90() -> None:
    """2026-12-30T04:00:00+01:90 yields None (invalid offset)."""
    stamp = "2026-12-30T04:00:00+01:90"
    assert _measured_hardware(stamp) is None


def test_invalid_plus_00_60() -> None:
    """+00:60 yields None (invalid offset minutes)."""
    stamp = "2026-12-30T04:00:00+00:60"
    assert _measured_hardware(stamp) is None


def test_invalid_minus_24_00() -> None:
    """-24:00 yields None (invalid offset hours)."""
    stamp = "2026-12-30T04:00:00-24:00"
    assert _measured_hardware(stamp) is None


def test_invalid_plus_0100_no_colon() -> None:
    """+0100 without colon yields None."""
    stamp = "2026-12-30T04:00:00+0100"
    assert _measured_hardware(stamp) is None


def test_invalid_missing_seconds() -> None:
    """Missing seconds yields None."""
    stamp = "2026-12-30T04:00Z"
    assert _measured_hardware(stamp) is None


def test_invalid_impossible_date() -> None:
    """Impossible calendar date yields None."""
    stamp = "2026-02-30T04:00:00Z"
    assert _measured_hardware(stamp) is None


def test_invalid_missing_timezone() -> None:
    """Missing timezone yields None."""
    stamp = "2026-12-30T04:00:00"
    assert _measured_hardware(stamp) is None


def test_invalid_space_separator() -> None:
    """Space separator yields None."""
    stamp = "2026-12-30 04:00:00Z"
    assert _measured_hardware(stamp) is None


def test_invalid_seconds_60() -> None:
    """Seconds 60 yields None."""
    stamp = "2026-12-30T04:00:60Z"
    assert _measured_hardware(stamp) is None


def test_invalid_extra_newline() -> None:
    """An extra newline yields None."""
    stamp = "2026-12-30T04:00:00Z\n"
    assert _measured_hardware(stamp) is None


def test_invalid_seven_digit_fraction() -> None:
    """A seven-digit fractional part yields None."""
    stamp = "2026-12-30T04:00:00.1234567Z"
    assert _measured_hardware(stamp) is None


def test_invalid_timezone_offset_with_seconds() -> None:
    """Timezone offset including seconds yields None."""
    stamp = "2026-12-30T04:00:00+01:00:00"
    assert _measured_hardware(stamp) is None
