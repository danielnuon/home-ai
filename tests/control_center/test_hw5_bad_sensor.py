"""Test that measured_hardware discards invalid sensor fields but keeps good ones.

Every test constructs a small synthetic ops dict, calls measured_hardware inside the test
body so that pytest collection succeeds even when the module does not exist yet, and
asserts that only the invalid field is None while legitimate neighbours survive.
"""

from datetime import UTC, datetime


def _build_ops(
    *,
    cpu_percent: object = 31.2,
    gpu_percent: object = 0,
    core_count: object = 18,
    memory_used_bytes: object = 1024,
    memory_total_bytes: object = 4096,
    swap_used_bytes: object = 123,
    disk_free_bytes: object = 300,
    disk_total_bytes: object = 2000,
) -> dict[str, object]:
    """Return a minimal ops dict with the hardware section populated."""
    return {
        "memory": {"level": "warning"},
        "thermal": {"state": "serious"},
        "hardware": {
            "sampled_at": "2026-12-29T09:30:00+00:00",
            "core_count": core_count,
            "cpu_percent": cpu_percent,
            "gpu_percent": gpu_percent,
            "memory_used_bytes": memory_used_bytes,
            "memory_total_bytes": memory_total_bytes,
            "swap_used_bytes": swap_used_bytes,
            "disk_free_bytes": disk_free_bytes,
            "disk_total_bytes": disk_total_bytes,
        },
    }


def test_valid_payload_returns_hardware() -> None:
    """A fully valid payload yields a MiniHardware with all fields set."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops()
    result = measured_hardware(ops)
    assert result is not None
    assert result.sampled_at == datetime(2026, 12, 29, 9, 30, 0, tzinfo=UTC)
    assert result.cpu_percent == 31.2
    assert result.gpu_percent == 0
    assert result.core_count == 18
    assert result.memory_used_bytes == 1024
    assert result.memory_total_bytes == 4096
    assert result.swap_used_bytes == 123
    assert result.disk_free_bytes == 300
    assert result.disk_total_bytes == 2000


def test_bool_cpu_percent_becomes_none() -> None:
    """A bool for cpu_percent makes only that field None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(cpu_percent=True)
    result = measured_hardware(ops)
    assert result is not None
    assert result.cpu_percent is None
    assert result.gpu_percent == 0
    assert result.core_count == 18


def test_string_cpu_percent_becomes_none() -> None:
    """A numeric string for cpu_percent makes only that field None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(cpu_percent="31.2")
    result = measured_hardware(ops)
    assert result is not None
    assert result.cpu_percent is None
    assert result.gpu_percent == 0


def test_nan_cpu_percent_becomes_none() -> None:
    """NaN for cpu_percent makes only that field None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(cpu_percent=float("nan"))
    result = measured_hardware(ops)
    assert result is not None
    assert result.cpu_percent is None
    assert result.gpu_percent == 0


def test_infinity_cpu_percent_becomes_none() -> None:
    """Infinity for cpu_percent makes only that field None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(cpu_percent=float("inf"))
    result = measured_hardware(ops)
    assert result is not None
    assert result.cpu_percent is None
    assert result.gpu_percent == 0


def test_negative_cpu_percent_becomes_none() -> None:
    """A negative cpu_percent makes only that field None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(cpu_percent=-1.0)
    result = measured_hardware(ops)
    assert result is not None
    assert result.cpu_percent is None
    assert result.gpu_percent == 0


def test_over_100_cpu_percent_becomes_none() -> None:
    """A cpu_percent above 100 makes only that field None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(cpu_percent=101.0)
    result = measured_hardware(ops)
    assert result is not None
    assert result.cpu_percent is None
    assert result.gpu_percent == 0


def test_over_100_gpu_percent_becomes_none() -> None:
    """A gpu_percent above 100 makes only that field None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(gpu_percent=101.0)
    result = measured_hardware(ops)
    assert result is not None
    assert result.cpu_percent == 31.2
    assert result.gpu_percent is None


def test_zero_core_count_disappears() -> None:
    """A core_count of 0 makes only that field None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(core_count=0)
    result = measured_hardware(ops)
    assert result is not None
    assert result.core_count is None
    assert result.cpu_percent == 31.2


def test_true_core_count_disappears() -> None:
    """A core_count of True (bool) makes only that field None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(core_count=True)
    result = measured_hardware(ops)
    assert result is not None
    assert result.core_count is None
    assert result.cpu_percent == 31.2


def test_negative_memory_used_disappears() -> None:
    """A negative memory_used_bytes makes only that field None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(memory_used_bytes=-1)
    result = measured_hardware(ops)
    assert result is not None
    assert result.memory_used_bytes is None
    assert result.memory_total_bytes == 4096


def test_memory_used_exceeds_total_disappears() -> None:
    """When used > capacity the used value is invalid but total stays."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(memory_used_bytes=9999, memory_total_bytes=4096)
    result = measured_hardware(ops)
    assert result is not None
    assert result.memory_used_bytes is None
    assert result.memory_total_bytes == 4096


def test_zero_memory_total_disappears() -> None:
    """A memory_total_bytes of zero makes only that field None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(memory_total_bytes=0)
    result = measured_hardware(ops)
    assert result is not None
    assert result.memory_total_bytes is None
    assert result.memory_used_bytes == 1024


def test_memory_used_not_exact_int_disappears() -> None:
    """A float memory_used_bytes makes only that field None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(memory_used_bytes=1024.5)
    result = measured_hardware(ops)
    assert result is not None
    assert result.memory_used_bytes is None


def test_int_beyond_max_disappears() -> None:
    """An int beyond 9007199254740991 makes the field None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(memory_used_bytes=9007199254740992)
    result = measured_hardware(ops)
    assert result is not None
    assert result.memory_used_bytes is None
    assert result.memory_total_bytes == 4096


def test_disk_free_exceeds_total_disappears() -> None:
    """disk_free_bytes > disk_total_bytes invalidates only the free value."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(disk_free_bytes=9999, disk_total_bytes=2000)
    result = measured_hardware(ops)
    assert result is not None
    assert result.disk_free_bytes is None
    assert result.disk_total_bytes == 2000


def test_missing_capacity_no_ratio() -> None:
    """If total capacity is missing, the used value must not claim validity."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(memory_total_bytes=0)
    result = measured_hardware(ops)
    assert result is not None
    assert result.memory_total_bytes is None


def test_timestamp_stays_valid() -> None:
    """Invalid fields must not affect a valid sampled_at timestamp."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(cpu_percent=-1.0, core_count=0)
    result = measured_hardware(ops)
    assert result is not None
    assert result.sampled_at == datetime(2026, 12, 29, 9, 30, 0, tzinfo=UTC)


def test_zero_percent_is_valid() -> None:
    """A zero percent value must not be invalidated."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(cpu_percent=0, gpu_percent=0)
    result = measured_hardware(ops)
    assert result is not None
    assert result.cpu_percent == 0
    assert result.gpu_percent == 0


def test_swap_used_bytes_negative_disappears() -> None:
    """A negative swap_used_bytes makes only that field None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(swap_used_bytes=-1)
    result = measured_hardware(ops)
    assert result is not None
    assert result.swap_used_bytes is None
    assert result.disk_free_bytes == 300


def test_negative_disk_total_disappears() -> None:
    """A negative disk_total_bytes makes only that field None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(disk_total_bytes=-1)
    result = measured_hardware(ops)
    assert result is not None
    assert result.disk_total_bytes is None
    assert result.disk_free_bytes == 300


def test_multiple_fields_invalid_only_those_none() -> None:
    """When several fields are invalid, only the invalid ones are None."""
    from control_center.backends.ops.hardware import measured_hardware

    ops = _build_ops(
        cpu_percent=-1.0,
        core_count=0,
        memory_used_bytes=-1,
        disk_free_bytes=9999,
    )
    result = measured_hardware(ops)
    assert result is not None
    assert result.cpu_percent is None
    assert result.core_count is None
    assert result.memory_used_bytes is None
    assert result.disk_free_bytes is None
    assert result.gpu_percent == 0
    assert result.memory_total_bytes == 4096
    assert result.swap_used_bytes == 123
    assert result.disk_total_bytes == 2000
