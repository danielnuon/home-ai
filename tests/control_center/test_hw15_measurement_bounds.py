"""Tests for measured_hardware boundary enforcement on individual fields."""

from typing import Any

from control_center.backends.ops.hardware import measured_hardware
from control_center.contract.status import MiniHardware

_MAX_BYTES: int = 9007199254740991


def _make_ops(hardware: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a synthetic ops dict for measured_hardware inputs."""
    ops: dict[str, Any] = {}
    if hardware is not None:
        ops["hardware"] = hardware
    return ops


def _default_hardware(**overrides: Any) -> dict[str, Any]:
    """Base hardware with sampled_at and cpu_percent, overridden by kwargs."""
    hw: dict[str, Any] = {
        "sampled_at": "2026-01-01T01:23:00Z",
        "cpu_percent": 42,
        "core_count": 1,
        "gpu_percent": 0,
        "memory_used_bytes": 1,
        "memory_total_bytes": 1,
        "swap_used_bytes": 1,
        "disk_free_bytes": 1,
        "disk_total_bytes": 1,
    }
    hw.update(overrides)
    return hw


def test_one_byte_capacities_and_used_free_survive() -> None:
    """memory_total_bytes=1 and disk_total_bytes=1 with used/free=1 survive."""
    ops = _make_ops(_default_hardware())
    result = measured_hardware(ops)
    assert result is not None
    assert result.memory_total_bytes == 1
    assert result.memory_used_bytes == 1
    assert result.disk_total_bytes == 1
    assert result.disk_free_bytes == 1


def test_core_count_boundary() -> None:
    """core_count=1 and 4096 survive; 4097 is dropped without losing cpu_percent."""
    for count in (1, 4096):
        ops = _make_ops(_default_hardware(core_count=count))
        result = measured_hardware(ops)
        assert result is not None
        assert result.core_count == count
        assert result.cpu_percent == 42
    ops = _make_ops(_default_hardware(core_count=4097))
    result = measured_hardware(ops)
    assert result is not None
    assert result.core_count is None
    assert result.cpu_percent == 42


def test_byte_fields_max_survives() -> None:
    """Each of the five byte fields independently accepts MAX_BYTES."""
    for field in (
        "memory_total_bytes",
        "memory_used_bytes",
        "swap_used_bytes",
        "disk_free_bytes",
        "disk_total_bytes",
    ):
        base = _default_hardware()
        # Leave unrelated totals out when checking used and free
        if field == "memory_used_bytes":
            base.pop("memory_total_bytes", None)
        elif field == "disk_free_bytes":
            base.pop("disk_total_bytes", None)
        base[field] = _MAX_BYTES
        ops = _make_ops(base)
        result = measured_hardware(ops)
        assert result is not None
        assert getattr(result, field) == _MAX_BYTES, f"{field}"


def test_byte_fields_overflow_becomes_none() -> None:
    """Each of the five byte fields independently drops to None at MAX_BYTES+1."""
    overflow: int = _MAX_BYTES + 1
    for field in (
        "memory_total_bytes",
        "memory_used_bytes",
        "swap_used_bytes",
        "disk_free_bytes",
        "disk_total_bytes",
    ):
        base = _default_hardware()
        # Leave unrelated totals out when checking used and free
        if field == "memory_used_bytes":
            base.pop("memory_total_bytes", None)
        elif field == "disk_free_bytes":
            base.pop("disk_total_bytes", None)
        base[field] = overflow
        ops = _make_ops(base)
        result = measured_hardware(ops)
        assert result is not None
        assert getattr(result, field) is None, f"{field}"


def test_simulated_is_false() -> None:
    """Require the model, read its attributes and check simulated is False."""
    ops = _make_ops(_default_hardware())
    result = measured_hardware(ops)
    assert isinstance(result, MiniHardware)
    assert result.simulated is False
