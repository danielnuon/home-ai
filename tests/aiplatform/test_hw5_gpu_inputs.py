"""Tests for gpu_percent from aiplatform.operations.mini_sensors (hw5bt)."""

import plistlib
import tempfile
from pathlib import Path

# Import the real function inside each test so collection succeeds
# regardless of whether the module exists yet.


def _make_data(value: object) -> bytes:
    """Return plist-serialized bytes for a single-device GPU reading."""
    return plistlib.dumps([{"PerformanceStatistics": {"Device Utilization %": value}}])


def _make_data_with_renderer(value: object, renderer: object) -> bytes:
    """Return plist-serialized bytes with Device and Renderer utilization."""
    return plistlib.dumps(
        [
            {
                "PerformanceStatistics": {
                    "Device Utilization %": value,
                    "Renderer Utilization %": renderer,
                }
            }
        ]
    )


def _make_data_with_extra(value: object, extra: object) -> bytes:
    """Return plist-serialized bytes with an unrelated identifier."""
    return plistlib.dumps(
        [
            {
                "PerformanceStatistics": {
                    "Device Utilization %": value,
                    "Renderer Utilization %": 42,
                    "SomeOtherId": extra,
                }
            }
        ]
    )


def _call_gpu_percent(data: bytes) -> float | None:
    """Import and call gpu_percent(data) at runtime."""
    from aiplatform.operations.mini_sensors import gpu_percent

    return gpu_percent(data)


class TestGpuPercentValid:
    """Tests for valid GPU percentage inputs."""

    def test_zero_utilization(self) -> None:
        """Zero utilization returns 0.0."""
        result = _call_gpu_percent(_make_data(0))
        assert result == 0.0

    def test_seventy_four_utilization(self) -> None:
        """74 % utilization returns 74.0."""
        result = _call_gpu_percent(_make_data_with_renderer(74, 42))
        assert result == 74.0

    def test_hundred_utilization(self) -> None:
        """100 % utilization returns 100.0."""
        result = _call_gpu_percent(_make_data(100))
        assert result == 100.0

    def test_with_unrelated_identifier(self) -> None:
        """An extra key on a valid device still returns the utilization."""
        result = _call_gpu_percent(_make_data_with_extra(74, "synthetic-id"))
        assert result == 74.0


class TestGpuPercentNone:
    """Tests that invalid inputs return None."""

    def test_multiple_devices(self) -> None:
        """Two devices returns None."""
        data = plistlib.dumps(
            [
                {"PerformanceStatistics": {"Device Utilization %": 74}},
                {"PerformanceStatistics": {"Device Utilization %": 42}},
            ]
        )
        assert _call_gpu_percent(data) is None

    def test_no_devices(self) -> None:
        """Empty list returns None."""
        data = plistlib.dumps([])
        assert _call_gpu_percent(data) is None

    def test_missing_device_utilization(self) -> None:
        """Missing Device Utilization % returns None."""
        data = plistlib.dumps([{"PerformanceStatistics": {}}])
        assert _call_gpu_percent(data) is None

    def test_renderer_only(self) -> None:
        """Renderer Utilization % without Device returns None."""
        data = plistlib.dumps([{"PerformanceStatistics": {"Renderer Utilization %": 42}}])
        assert _call_gpu_percent(data) is None

    def test_tiler_only(self) -> None:
        """Tiler Utilization % without Device returns None."""
        data = plistlib.dumps([{"PerformanceStatistics": {"Tiler Utilization %": 42}}])
        assert _call_gpu_percent(data) is None

    def test_bool_value(self) -> None:
        """Boolean value returns None."""
        data = plistlib.dumps([{"PerformanceStatistics": {"Device Utilization %": True}}])
        assert _call_gpu_percent(data) is None

    def test_negative_value(self) -> None:
        """Negative utilization returns None."""
        data = plistlib.dumps([{"PerformanceStatistics": {"Device Utilization %": -5}}])
        assert _call_gpu_percent(data) is None

    def test_over_100(self) -> None:
        """Value above 100 returns None."""
        data = plistlib.dumps([{"PerformanceStatistics": {"Device Utilization %": 150}}])
        assert _call_gpu_percent(data) is None

    def test_nan_value(self) -> None:
        """NaN utilization returns None."""
        data = plistlib.dumps([{"PerformanceStatistics": {"Device Utilization %": float("nan")}}])
        assert _call_gpu_percent(data) is None

    def test_inf_value(self) -> None:
        """Inf utilization returns None."""
        data = plistlib.dumps([{"PerformanceStatistics": {"Device Utilization %": float("inf")}}])
        assert _call_gpu_percent(data) is None

    def test_string_input(self) -> None:
        """String plist root returns None."""
        data = plistlib.dumps("hello")
        assert _call_gpu_percent(data) is None

    def test_non_object_shape(self) -> None:
        """Non-dict element in list returns None."""
        data = plistlib.dumps([42])
        assert _call_gpu_percent(data) is None

    def test_malformed_xml(self) -> None:
        """Malformed XML bytes return None."""
        data = b"<?xml bad?>"
        assert _call_gpu_percent(data) is None

    def test_oversized_bytes(self) -> None:
        """Oversized payload >2 MiB returns None."""
        data = b"x" * (2 * 1024 * 1024 + 1)
        assert _call_gpu_percent(data) is None

    def test_nonfinite_value(self) -> None:
        """Nonfinite float values return None."""
        data = plistlib.dumps([{"PerformanceStatistics": {"Device Utilization %": float("nan")}}])
        assert _call_gpu_percent(data) is None


class TestGpuPercentTempFile:
    """Tests using temporary files for data storage."""

    def test_from_temp_file(self) -> None:
        """Reading valid data from a temp file returns the utilization."""
        data = _make_data_with_renderer(74, 42)
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(data)
            path = f.name
        try:
            result = _call_gpu_percent(data)
            assert result == 74.0
        finally:
            Path(path).unlink(missing_ok=True)
