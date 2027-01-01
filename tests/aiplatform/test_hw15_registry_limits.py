"""Tests for gpu_percent registry byte cap and value range limits."""

import plistlib

from aiplatform.operations.mini_sensors import gpu_percent


def _xml_payload(value: float | int) -> bytes:
    """Return XML plist bytes for a single-device GPU reading."""
    return plistlib.dumps(
        [{"PerformanceStatistics": {"Device Utilization %": value}}],
        fmt=plistlib.FMT_XML,
    )


def test_capped_fixture_preserves_seven_at_cap() -> None:
    """At exactly REGISTRY_LIMIT bytes gpu_percent returns 7.0."""
    data = _xml_payload(7)
    padded = data.ljust(2097152, b" ")
    result = gpu_percent(padded)
    assert result == 7.0


def test_one_byte_beyond_cap_returns_none() -> None:
    """One byte past the cap gpu_percent returns None."""
    data = _xml_payload(7)
    padded = data.ljust(2097152, b" ") + b" "
    result = gpu_percent(padded)
    assert result is None


def test_same_data_plus_space_parses_identically() -> None:
    """Adding a space to valid XML still parses to the original device list."""
    data = _xml_payload(7)
    padded = data.ljust(2097152, b" ") + b" "
    devices = plistlib.loads(padded, fmt=plistlib.FMT_XML)
    assert devices == [{"PerformanceStatistics": {"Device Utilization %": 7}}]
    assert plistlib.loads(data.ljust(2097152, b" "), fmt=plistlib.FMT_XML) == devices


def test_small_unpadded_accepts_99_75_and_100_0() -> None:
    """Small unpadded input accepts 99.75 and 100.0."""
    assert gpu_percent(_xml_payload(99.75)) == 99.75
    assert gpu_percent(_xml_payload(100.0)) == 100.0


def test_small_unpadded_drops_100_25() -> None:
    """Small unpadded input drops 100.25 as out of range."""
    assert gpu_percent(_xml_payload(100.25)) is None
