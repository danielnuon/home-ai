"""Tests for the MiniHardware snapshot model and its integration into SystemOverview."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from control_center.contract.status import (
    HealthCheck,
    MiniHardware,
    ModelTimeShare,
    PoolState,
    StatusLabel,
    SystemOverview,
    Thermal,
)


class TestMiniHardwareDefaults:
    """Test default values for missing fields."""

    def test_all_defaults(self):
        """When only sampled_at is given, all other fields default to None or False."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        hw = MiniHardware(sampled_at=now)
        assert hw.sampled_at == now
        assert hw.cpu_percent is None
        assert hw.gpu_percent is None
        assert hw.core_count is None
        assert hw.memory_used_bytes is None
        assert hw.memory_total_bytes is None
        assert hw.swap_used_bytes is None
        assert hw.disk_free_bytes is None
        assert hw.disk_total_bytes is None
        assert hw.pressure is None
        assert hw.thermal is None
        assert hw.simulated is False


class TestMiniHardwareSampledAt:
    """Test that sampled_at requires an aware datetime."""

    def test_aware_datetime_accepted(self):
        """An aware datetime is accepted."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        hw = MiniHardware(sampled_at=now)
        assert hw.sampled_at == now

    def test_naive_datetime_rejected(self):
        """A naive datetime raises ValidationError."""
        naive = datetime(2025, 1, 1, 12, 0, 0)
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=naive)


class TestMiniHardwarePercentages:
    """Test valid and invalid cpu_percent and gpu_percent values."""

    def test_zero_percent(self):
        """Zero percent is valid."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        hw = MiniHardware(sampled_at=now, cpu_percent=0.0, gpu_percent=0.0)
        assert hw.cpu_percent == 0.0
        assert hw.gpu_percent == 0.0

    def test_hundred_percent(self):
        """One hundred percent is valid."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        hw = MiniHardware(sampled_at=now, cpu_percent=100.0, gpu_percent=100.0)
        assert hw.cpu_percent == 100.0
        assert hw.gpu_percent == 100.0

    def test_normal_percent(self):
        """A normal percent value is accepted."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        hw = MiniHardware(sampled_at=now, cpu_percent=42.5, gpu_percent=67.3)
        assert hw.cpu_percent == 42.5
        assert hw.gpu_percent == 67.3

    def test_negative_percent_rejected(self):
        """Negative percent values are rejected."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, cpu_percent=-1.0)
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, gpu_percent=-0.5)

    def test_percent_over_100_rejected(self):
        """Percent values over 100 are rejected."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, cpu_percent=101.0)
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, gpu_percent=150.0)

    def test_infinity_rejected(self):
        """Infinity values are rejected for percent fields."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, cpu_percent=float("inf"))
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, gpu_percent=float("inf"))

    def test_nan_rejected(self):
        """NaN values are rejected for percent fields."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, cpu_percent=float("nan"))
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, gpu_percent=float("nan"))


class TestMiniHardwareIntegerFields:
    """Test integer fields with bounds and type restrictions."""

    def test_core_count_bounds(self):
        """core_count must be >= 1 and <= 4096."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        hw = MiniHardware(sampled_at=now, core_count=1)
        assert hw.core_count == 1
        hw = MiniHardware(sampled_at=now, core_count=4096)
        assert hw.core_count == 4096
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, core_count=0)
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, core_count=4097)

    def test_memory_total_bytes_min(self):
        """memory_total_bytes must be >= 1."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        hw = MiniHardware(sampled_at=now, memory_total_bytes=1)
        assert hw.memory_total_bytes == 1
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, memory_total_bytes=0)

    def test_disk_total_bytes_min(self):
        """disk_total_bytes must be >= 1."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        hw = MiniHardware(sampled_at=now, disk_total_bytes=1)
        assert hw.disk_total_bytes == 1
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, disk_total_bytes=0)

    def test_memory_used_bytes_zero_ok(self):
        """memory_used_bytes can be 0."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        hw = MiniHardware(sampled_at=now, memory_used_bytes=0)
        assert hw.memory_used_bytes == 0

    def test_max_int_boundary(self):
        """Values at the max boundary 9007199254740991 are accepted."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        hw = MiniHardware(sampled_at=now, memory_total_bytes=9007199254740991)
        assert hw.memory_total_bytes == 9007199254740991
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, memory_total_bytes=9007199254740992)

    def test_boolean_refused_for_int_fields(self):
        """Booleans are refused for integer fields with strict=True."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, core_count=True)
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, memory_used_bytes=False)


class TestMiniHardwarePressureThermal:
    """Test pressure and thermal field validation."""

    def test_pressure_levels(self):
        """Only valid pressure levels are accepted."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        for level in ["normal", "warning", "critical"]:
            hw = MiniHardware(sampled_at=now, pressure=level)
            assert hw.pressure == level
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, pressure="unknown")

    def test_thermal_levels(self):
        """Only valid thermal levels are accepted."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        for level in ["nominal", "fair", "serious", "critical"]:
            hw = MiniHardware(sampled_at=now, thermal=level)
            assert hw.thermal == level
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=now, thermal="unknown")


class TestSystemOverviewHardware:
    """Test hardware field on SystemOverview."""

    def test_hardware_none_by_default(self):
        """hardware defaults to None."""
        datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        so = SystemOverview(
            summary=StatusLabel(status="healthy", label="ok"),
            machine="test-machine",
            zones=[],
            pressure=StatusLabel(status="healthy", label="ok"),
            pressure_level="normal",
            swap="none",
            tiles=[],
            rows=[],
            pool=PoolState(mode="L", label="ok", loaded=[], can_end=False, options=[]),
            lanes=[],
            cpu=[],
            thermal=Thermal(
                state=StatusLabel(status="healthy", label="ok"),
                step="a",
                serious_minutes=0,
                note="",
            ),
            drives=[],
            model_time=ModelTimeShare(
                share_pct=0, floor_pct=0, status=StatusLabel(status="healthy", label="ok"), note=""
            ),
            health_check=HealthCheck(
                at=datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC),
                summary=StatusLabel(status="healthy", label="ok"),
                rows=[],
            ),
        )
        assert so.hardware is None

    def test_hardware_with_value(self):
        """hardware accepts a MiniHardware instance."""
        now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        hw = MiniHardware(sampled_at=now, cpu_percent=50.0)
        so = SystemOverview(
            summary=StatusLabel(status="healthy", label="ok"),
            machine="test-machine",
            zones=[],
            pressure=StatusLabel(status="healthy", label="ok"),
            pressure_level="normal",
            swap="none",
            tiles=[],
            rows=[],
            pool=PoolState(mode="L", label="ok", loaded=[], can_end=False, options=[]),
            lanes=[],
            cpu=[],
            thermal=Thermal(
                state=StatusLabel(status="healthy", label="ok"),
                step="a",
                serious_minutes=0,
                note="",
            ),
            drives=[],
            model_time=ModelTimeShare(
                share_pct=0, floor_pct=0, status=StatusLabel(status="healthy", label="ok"), note=""
            ),
            health_check=HealthCheck(
                at=datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC),
                summary=StatusLabel(status="healthy", label="ok"),
                rows=[],
            ),
            hardware=hw,
        )
        assert so.hardware is hw
        assert so.hardware.cpu_percent == 50.0
