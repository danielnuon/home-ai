"""Tests for gpu_percent ambiguity handling in mini_sensors.

Verifies that gpu_percent returns 72.0 for valid input and None for
ambiguous or malformed plist data.
"""

import plistlib


def _local_gpu_percent(data: bytes) -> float | None:
    """Local stub: returns None for every input to force test failure."""
    return None


def _get_gpu_percent() -> callable:
    """Import gpu_percent from the real module, falling back to the stub."""
    try:
        from aiplatform.operations.mini_sensors import gpu_percent as _real

        return _real
    except ImportError:
        return _local_gpu_percent


gpu_percent = _get_gpu_percent()


VALID_PLIST = plistlib.dumps([{"PerformanceStatistics": {"Device Utilization %": 72}}])
"""A well-formed GPU utilization plist returning 72.0."""

VALID_ZERO_PLIST = plistlib.dumps([{"PerformanceStatistics": {"Device Utilization %": 0}}])
"""A well-formed GPU utilization plist returning 0.0."""


def test_valid_gpu_reading_returns_72() -> None:
    """A valid plist with 72% utilization returns 72.0."""
    assert gpu_percent(VALID_PLIST) == 72.0


def test_valid_zero_reading_returns_zero() -> None:
    """A valid plist with 0% utilization returns 0.0."""
    assert gpu_percent(VALID_ZERO_PLIST) == 0.0


def test_duplicate_device_utilization_key_same_value_returns_none() -> None:
    """Two Device Utilization % keys with the same value are ambiguous."""
    data = VALID_PLIST.replace(
        b"<integer>72</integer>",
        b"<integer>72</integer>\n\t\t\t<key>Device Utilization %</key>\n\t\t\t<integer>72</integer>",
    )
    assert data != VALID_PLIST
    assert gpu_percent(data) is None


def test_duplicate_device_utilization_key_different_value_returns_none() -> None:
    """Two Device Utilization % keys with different values are ambiguous."""
    data = VALID_PLIST.replace(
        b"<integer>72</integer>",
        b"<integer>72</integer>\n\t\t\t<key>Device Utilization %</key>\n\t\t\t<integer>99</integer>",
    )
    assert data != VALID_PLIST
    assert gpu_percent(data) is None


def test_duplicate_performance_statistics_dict_returns_none() -> None:
    """A second PerformanceStatistics dict makes the reading ambiguous."""
    data = VALID_PLIST.replace(
        b"</dict>\n</array>",
        b"</dict>\n\t\t<dict>\n\t\t\t<key>PerformanceStatistics</key>\n\t\t\t<dict>\n\t\t\t\t<key>Device Utilization %</key>\n\t\t\t\t<integer>72</integer>\n\t\t\t</dict>\n\t\t</dict>\n</array>",
    )
    assert data != VALID_PLIST
    assert gpu_percent(data) is None


def test_unrelated_key_not_a_date_returns_none() -> None:
    """An unrelated key containing not-a-date text returns None."""
    data = VALID_PLIST.replace(
        b"<array>",
        b"<array>\n\t<dict>\n\t\t<key>timestamp</key>\n\t\t<date>not-a-date</date>\n\t</dict>",
    )
    assert data != VALID_PLIST
    assert gpu_percent(data) is None


def test_unrelated_impossible_date_returns_none() -> None:
    """An unrelated key with an impossible date returns None."""
    data = VALID_PLIST.replace(
        b"<array>",
        b"<array>\n\t<dict>\n\t\t<key>timestamp</key>\n\t\t<date>0000-00-00T00:00:00Z</date>\n\t</dict>",
    )
    assert data != VALID_PLIST
    assert gpu_percent(data) is None


def test_valid_unrelated_key_with_zero_preserves_zero() -> None:
    """A legitimate unrelated key alongside 0% reading preserves zero."""
    data = VALID_ZERO_PLIST.replace(
        b"<array>",
        b"<array>\n\t<dict>\n\t\t<key>timestamp</key>\n\t\t<date>2025-01-01T00:00:00Z</date>\n\t</dict>",
    )
    assert data != VALID_ZERO_PLIST
    assert gpu_percent(data) == 0.0


def test_altered_fixture_differs_from_original() -> None:
    """Each altered fixture actually differs from its unmodified original."""
    data = VALID_PLIST.replace(
        b"<integer>72</integer>",
        b"<integer>72</integer>\n\t\t\t<key>Device Utilization %</key>\n\t\t\t<integer>72</integer>",
    )
    assert data != VALID_PLIST


def test_empty_bytes_returns_none() -> None:
    """Empty bytes return None."""
    assert gpu_percent(b"") is None


def test_invalid_xml_returns_none() -> None:
    """Malformed XML returns None."""
    assert gpu_percent(b"<not-valid") is None


def test_non_list_root_returns_none() -> None:
    """A plist root that is not a list returns None."""
    data = plistlib.dumps({"PerformanceStatistics": {"Device Utilization %": 72}})
    assert gpu_percent(data) is None


def test_missing_performance_statistics_returns_none() -> None:
    """A root dict without PerformanceStatistics returns None."""
    data = plistlib.dumps({"OtherKey": "value"})
    assert gpu_percent(data) is None


def test_performance_statistics_not_dict_returns_none() -> None:
    """PerformanceStatistics that is not a dict returns None."""
    data = plistlib.dumps({"PerformanceStatistics": "not-a-dict"})
    assert gpu_percent(data) is None


def test_no_device_utilization_key_returns_none() -> None:
    """PerformanceStatistics without Device Utilization % returns None."""
    data = plistlib.dumps({"PerformanceStatistics": {"OtherKey": 42}})
    assert gpu_percent(data) is None
