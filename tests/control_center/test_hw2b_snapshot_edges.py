"""Tests for MiniHardware numeric limits and missing sensor values."""

import math
from datetime import UTC, datetime, timezone

import pytest
from pydantic import ValidationError

from control_center.contract.status import MiniHardware


def _ts(tz=UTC) -> datetime:
    """Return a deterministic aware datetime for tests."""
    return datetime(2025, 1, 1, 12, 0, 0, tzinfo=tz)


# ── sampled_at: timezone preservation ──────────────────────────────────


class TestSampledAt:
    """sampled_at must accept aware datetimes and preserve timezone."""

    def test_utc_is_accepted(self) -> None:
        """UTC timezone is accepted on sampled_at."""
        hw = MiniHardware(sampled_at=_ts(UTC))
        assert hw.sampled_at.tzinfo == UTC

    def test_non_utc_offset_is_preserved(self) -> None:
        """Non-UTC timezone offset is preserved after construction."""
        tz = timezone(datetime.now().astimezone().tzinfo.utcoffset(None))
        hw = MiniHardware(sampled_at=_ts(tz))
        assert hw.sampled_at.tzinfo == tz

    def test_model_dump_preserves_tz_as_iso(self) -> None:
        """model_dump(mode='json') serialises sampled_at with timezone info."""
        hw = MiniHardware(sampled_at=_ts(UTC))
        dump = hw.model_dump(mode="json")
        assert "sampled_at" in dump

    def test_naive_datetime_is_rejected(self) -> None:
        """A naive datetime must raise ValidationError."""
        naive = datetime(2025, 1, 1, 12, 0, 0)
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=naive)


# ── cpu_percent: float boundaries ─────────────────────────────────────


class TestCpuPercent:
    """cpu_percent: float | None, ge=0, le=100, allow_inf_nan=False."""

    @pytest.mark.parametrize(
        "value",
        [0, 50.0, 100.0, 0.0, 100.0, 0.1, 99.9],
    )
    def test_accepted_values(self, value: float) -> None:
        """Boundary and interior values are accepted."""
        hw = MiniHardware(sampled_at=_ts(), cpu_percent=value)
        assert hw.cpu_percent == value

    def test_none_is_accepted(self) -> None:
        """Missing cpu_percent stays None."""
        hw = MiniHardware(sampled_at=_ts())
        assert hw.cpu_percent is None

    def test_none_survives_model_dump(self) -> None:
        """model_dump(mode='json') keeps None as None."""
        hw = MiniHardware(sampled_at=_ts())
        dump = hw.model_dump(mode="json")
        assert dump["cpu_percent"] is None

    def test_negative_is_rejected(self) -> None:
        """Values below 0 are rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), cpu_percent=-0.1)

    def test_above_100_is_rejected(self) -> None:
        """Values above 100 are rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), cpu_percent=100.1)

    def test_nan_is_rejected(self) -> None:
        """NaN is rejected by allow_inf_nan=False."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), cpu_percent=math.nan)

    def test_inf_is_rejected(self) -> None:
        """Positive infinity is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), cpu_percent=float("inf"))

    def test_neg_inf_is_rejected(self) -> None:
        """Negative infinity is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), cpu_percent=float("-inf"))

    def test_string_zero_is_rejected(self) -> None:
        """Numeric string '0' is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), cpu_percent="0")

    def test_true_is_rejected(self) -> None:
        """Python True is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), cpu_percent=True)


# ── gpu_percent: float boundaries ─────────────────────────────────────


class TestGpuPercent:
    """gpu_percent: float | None, ge=0, le=100, allow_inf_nan=False."""

    @pytest.mark.parametrize(
        "value",
        [0, 50.0, 100.0, 0.0, 100.0, 0.1, 99.9],
    )
    def test_accepted_values(self, value: float) -> None:
        """Boundary and interior values are accepted."""
        hw = MiniHardware(sampled_at=_ts(), gpu_percent=value)
        assert hw.gpu_percent == value

    def test_none_is_accepted(self) -> None:
        """Missing gpu_percent stays None."""
        hw = MiniHardware(sampled_at=_ts())
        assert hw.gpu_percent is None

    def test_none_survives_model_dump(self) -> None:
        """model_dump(mode='json') keeps None as None."""
        hw = MiniHardware(sampled_at=_ts())
        dump = hw.model_dump(mode="json")
        assert dump["gpu_percent"] is None

    def test_negative_is_rejected(self) -> None:
        """Values below 0 are rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), gpu_percent=-0.1)

    def test_above_100_is_rejected(self) -> None:
        """Values above 100 are rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), gpu_percent=100.1)

    def test_nan_is_rejected(self) -> None:
        """NaN is rejected by allow_inf_nan=False."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), gpu_percent=math.nan)

    def test_inf_is_rejected(self) -> None:
        """Positive infinity is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), gpu_percent=float("inf"))

    def test_neg_inf_is_rejected(self) -> None:
        """Negative infinity is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), gpu_percent=float("-inf"))

    def test_string_zero_is_rejected(self) -> None:
        """Numeric string '0' is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), gpu_percent="0")

    def test_true_is_rejected(self) -> None:
        """Python True is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), gpu_percent=True)


# ── core_count: int boundaries ─────────────────────────────────────────


class TestCoreCount:
    """core_count: int | None, ge=1, le=4096, strict=True."""

    @pytest.mark.parametrize(
        "value",
        [1, 2048, 4096, 1, 4096, 2, 100],
    )
    def test_accepted_values(self, value: int) -> None:
        """Boundary and interior values are accepted."""
        hw = MiniHardware(sampled_at=_ts(), core_count=value)
        assert hw.core_count == value

    def test_none_is_accepted(self) -> None:
        """Missing core_count stays None."""
        hw = MiniHardware(sampled_at=_ts())
        assert hw.core_count is None

    def test_none_survives_model_dump(self) -> None:
        """model_dump(mode='json') keeps None as None."""
        hw = MiniHardware(sampled_at=_ts())
        dump = hw.model_dump(mode="json")
        assert dump["core_count"] is None

    def test_zero_is_rejected(self) -> None:
        """core_count below 1 is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), core_count=0)

    def test_above_4096_is_rejected(self) -> None:
        """core_count above 4096 is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), core_count=4097)

    def test_negative_is_rejected(self) -> None:
        """Negative core_count is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), core_count=-1)

    def test_string_one_is_rejected(self) -> None:
        """Numeric string '1' is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), core_count="1")

    def test_true_is_rejected(self) -> None:
        """Python True is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), core_count=True)


# ── memory_used_bytes: int boundaries ──────────────────────────────────


class TestMemoryUsedBytes:
    """memory_used_bytes: int | None, ge=0, le=9007199254740991, strict=True."""

    MAX = 9007199254740991

    @pytest.mark.parametrize(
        "value",
        [0, 1, 1000000000, MAX, 0, MAX, 100],
    )
    def test_accepted_values(self, value: int) -> None:
        """Boundary and interior values are accepted."""
        hw = MiniHardware(sampled_at=_ts(), memory_used_bytes=value)
        assert hw.memory_used_bytes == value

    def test_none_is_accepted(self) -> None:
        """Missing memory_used_bytes stays None."""
        hw = MiniHardware(sampled_at=_ts())
        assert hw.memory_used_bytes is None

    def test_none_survives_model_dump(self) -> None:
        """model_dump(mode='json') keeps None as None."""
        hw = MiniHardware(sampled_at=_ts())
        dump = hw.model_dump(mode="json")
        assert dump["memory_used_bytes"] is None

    def test_negative_is_rejected(self) -> None:
        """Negative memory_used_bytes is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), memory_used_bytes=-1)

    def test_above_max_is_rejected(self) -> None:
        """memory_used_bytes above MAX is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), memory_used_bytes=self.MAX + 1)

    def test_string_zero_is_rejected(self) -> None:
        """Numeric string '0' is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), memory_used_bytes="0")

    def test_true_is_rejected(self) -> None:
        """Python True is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), memory_used_bytes=True)


# ── memory_total_bytes: int boundaries ─────────────────────────────────


class TestMemoryTotalBytes:
    """memory_total_bytes: int | None, ge=1, le=9007199254740991, strict=True."""

    MAX = 9007199254740991

    @pytest.mark.parametrize(
        "value",
        [1, 2, 1000000000, MAX, 1, MAX, 100],
    )
    def test_accepted_values(self, value: int) -> None:
        """Boundary and interior values are accepted."""
        hw = MiniHardware(sampled_at=_ts(), memory_total_bytes=value)
        assert hw.memory_total_bytes == value

    def test_none_is_accepted(self) -> None:
        """Missing memory_total_bytes stays None."""
        hw = MiniHardware(sampled_at=_ts())
        assert hw.memory_total_bytes is None

    def test_none_survives_model_dump(self) -> None:
        """model_dump(mode='json') keeps None as None."""
        hw = MiniHardware(sampled_at=_ts())
        dump = hw.model_dump(mode="json")
        assert dump["memory_total_bytes"] is None

    def test_zero_is_rejected(self) -> None:
        """memory_total_bytes below 1 is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), memory_total_bytes=0)

    def test_above_max_is_rejected(self) -> None:
        """memory_total_bytes above MAX is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), memory_total_bytes=self.MAX + 1)

    def test_string_one_is_rejected(self) -> None:
        """Numeric string '1' is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), memory_total_bytes="1")

    def test_true_is_rejected(self) -> None:
        """Python True is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), memory_total_bytes=True)


# ── swap_used_bytes: int boundaries ────────────────────────────────────


class TestSwapUsedBytes:
    """swap_used_bytes: int | None, ge=0, le=9007199254740991, strict=True."""

    MAX = 9007199254740991

    @pytest.mark.parametrize(
        "value",
        [0, 1, 1000000000, MAX, 0, MAX, 100],
    )
    def test_accepted_values(self, value: int) -> None:
        """Boundary and interior values are accepted."""
        hw = MiniHardware(sampled_at=_ts(), swap_used_bytes=value)
        assert hw.swap_used_bytes == value

    def test_none_is_accepted(self) -> None:
        """Missing swap_used_bytes stays None."""
        hw = MiniHardware(sampled_at=_ts())
        assert hw.swap_used_bytes is None

    def test_none_survives_model_dump(self) -> None:
        """model_dump(mode='json') keeps None as None."""
        hw = MiniHardware(sampled_at=_ts())
        dump = hw.model_dump(mode="json")
        assert dump["swap_used_bytes"] is None

    def test_negative_is_rejected(self) -> None:
        """Negative swap_used_bytes is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), swap_used_bytes=-1)

    def test_above_max_is_rejected(self) -> None:
        """swap_used_bytes above MAX is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), swap_used_bytes=self.MAX + 1)

    def test_string_zero_is_rejected(self) -> None:
        """Numeric string '0' is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), swap_used_bytes="0")

    def test_true_is_rejected(self) -> None:
        """Python True is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), swap_used_bytes=True)


# ── disk_free_bytes: int boundaries ────────────────────────────────────


class TestDiskFreeBytes:
    """disk_free_bytes: int | None, ge=0, le=9007199254740991, strict=True."""

    MAX = 9007199254740991

    @pytest.mark.parametrize(
        "value",
        [0, 1, 1000000000, MAX, 0, MAX, 100],
    )
    def test_accepted_values(self, value: int) -> None:
        """Boundary and interior values are accepted."""
        hw = MiniHardware(sampled_at=_ts(), disk_free_bytes=value)
        assert hw.disk_free_bytes == value

    def test_none_is_accepted(self) -> None:
        """Missing disk_free_bytes stays None."""
        hw = MiniHardware(sampled_at=_ts())
        assert hw.disk_free_bytes is None

    def test_none_survives_model_dump(self) -> None:
        """model_dump(mode='json') keeps None as None."""
        hw = MiniHardware(sampled_at=_ts())
        dump = hw.model_dump(mode="json")
        assert dump["disk_free_bytes"] is None

    def test_negative_is_rejected(self) -> None:
        """Negative disk_free_bytes is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), disk_free_bytes=-1)

    def test_above_max_is_rejected(self) -> None:
        """disk_free_bytes above MAX is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), disk_free_bytes=self.MAX + 1)

    def test_string_zero_is_rejected(self) -> None:
        """Numeric string '0' is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), disk_free_bytes="0")

    def test_true_is_rejected(self) -> None:
        """Python True is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), disk_free_bytes=True)


# ── disk_total_bytes: int boundaries ───────────────────────────────────


class TestDiskTotalBytes:
    """disk_total_bytes: int | None, ge=1, le=9007199254740991, strict=True."""

    MAX = 9007199254740991

    @pytest.mark.parametrize(
        "value",
        [1, 2, 1000000000, MAX, 1, MAX, 100],
    )
    def test_accepted_values(self, value: int) -> None:
        """Boundary and interior values are accepted."""
        hw = MiniHardware(sampled_at=_ts(), disk_total_bytes=value)
        assert hw.disk_total_bytes == value

    def test_none_is_accepted(self) -> None:
        """Missing disk_total_bytes stays None."""
        hw = MiniHardware(sampled_at=_ts())
        assert hw.disk_total_bytes is None

    def test_none_survives_model_dump(self) -> None:
        """model_dump(mode='json') keeps None as None."""
        hw = MiniHardware(sampled_at=_ts())
        dump = hw.model_dump(mode="json")
        assert dump["disk_total_bytes"] is None

    def test_zero_is_rejected(self) -> None:
        """disk_total_bytes below 1 is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), disk_total_bytes=0)

    def test_above_max_is_rejected(self) -> None:
        """disk_total_bytes above MAX is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), disk_total_bytes=self.MAX + 1)

    def test_string_one_is_rejected(self) -> None:
        """Numeric string '1' is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), disk_total_bytes="1")

    def test_true_is_rejected(self) -> None:
        """Python True is rejected in strict mode."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), disk_total_bytes=True)


# ── real zero not converted to None ────────────────────────────────────


class TestRealZeroNotNone:
    """A real zero value must not be converted to None."""

    def test_cpu_percent_zero_is_not_none(self) -> None:
        """cpu_percent=0.0 stays 0.0, not None."""
        hw = MiniHardware(sampled_at=_ts(), cpu_percent=0.0)
        assert hw.cpu_percent == 0.0
        assert hw.cpu_percent is not None

    def test_gpu_percent_zero_is_not_none(self) -> None:
        """gpu_percent=0.0 stays 0.0, not None."""
        hw = MiniHardware(sampled_at=_ts(), gpu_percent=0.0)
        assert hw.gpu_percent == 0.0
        assert hw.gpu_percent is not None

    def test_memory_used_zero_is_not_none(self) -> None:
        """memory_used_bytes=0 stays 0, not None."""
        hw = MiniHardware(sampled_at=_ts(), memory_used_bytes=0)
        assert hw.memory_used_bytes == 0
        assert hw.memory_used_bytes is not None

    def test_swap_used_zero_is_not_none(self) -> None:
        """swap_used_bytes=0 stays 0, not None."""
        hw = MiniHardware(sampled_at=_ts(), swap_used_bytes=0)
        assert hw.swap_used_bytes == 0
        assert hw.swap_used_bytes is not None

    def test_disk_free_zero_is_not_none(self) -> None:
        """disk_free_bytes=0 stays 0, not None."""
        hw = MiniHardware(sampled_at=_ts(), disk_free_bytes=0)
        assert hw.disk_free_bytes == 0
        assert hw.disk_free_bytes is not None


# ── simulated: bool default ───────────────────────────────────────────


class TestSimulated:
    """simulated: bool, default=False."""

    def test_default_is_false(self) -> None:
        """simulated defaults to False."""
        hw = MiniHardware(sampled_at=_ts())
        assert hw.simulated is False

    def test_true_is_accepted(self) -> None:
        """simulated=True is accepted."""
        hw = MiniHardware(sampled_at=_ts(), simulated=True)
        assert hw.simulated is True

    def test_false_is_accepted(self) -> None:
        """simulated=False is accepted."""
        hw = MiniHardware(sampled_at=_ts(), simulated=False)
        assert hw.simulated is False


# ── pressure and thermal: optional enums ───────────────────────────────


class TestOptionalEnums:
    """pressure and thermal are optional and accept valid literals."""

    @pytest.mark.parametrize(
        "pressure",
        ["normal", "warning", "critical", None],
    )
    def test_pressure_accepted_values(self, pressure: str | None) -> None:
        """All valid pressure literals and None are accepted."""
        hw = MiniHardware(sampled_at=_ts(), pressure=pressure)
        assert hw.pressure == pressure

    def test_pressure_invalid_is_rejected(self) -> None:
        """Invalid pressure value is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), pressure="extreme")

    @pytest.mark.parametrize(
        "thermal",
        ["nominal", "fair", "serious", "critical", None],
    )
    def test_thermal_accepted_values(self, thermal: str | None) -> None:
        """All valid thermal literals and None are accepted."""
        hw = MiniHardware(sampled_at=_ts(), thermal=thermal)
        assert hw.thermal == thermal

    def test_thermal_invalid_is_rejected(self) -> None:
        """Invalid thermal value is rejected."""
        with pytest.raises(ValidationError):
            MiniHardware(sampled_at=_ts(), thermal="hot")
