"""Tests for measured_hardware live projection from ops dict to MiniHardware.

Imports the boundary inside each test so pytest collection succeeds and tests
fail against the current stub until the reviewer adds the implementation.
"""

from datetime import UTC, datetime
from typing import Any


def _make_ops(
    *,
    memory: dict[str, Any] | None = None,
    thermal: dict[str, Any] | None = None,
    hardware: dict[str, Any] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Build a synthetic ops dict for measured_hardware inputs."""
    ops: dict[str, Any] = {}
    if memory is not None:
        ops["memory"] = memory
    if thermal is not None:
        ops["thermal"] = thermal
    if hardware is not None:
        ops["hardware"] = hardware
    ops.update(extra)
    return ops


def _import_measured_hardware():
    """Import measured_hardware inside the test so collection passes."""
    from control_center.backends.ops.hardware import measured_hardware

    return measured_hardware


def test_measured_hardware_returns_model_with_all_12_fields() -> None:
    """Valid ops with hardware yields a MiniHardware with exactly 12 fields."""
    measured_hardware = _import_measured_hardware()
    ops = _make_ops(
        memory={"level": "warning"},
        thermal={"state": "serious", "step": "serious"},
        hardware={
            "sampled_at": "2026-12-29T09:30:00+00:00",
            "core_count": 18,
            "cpu_percent": 31.2,
            "gpu_percent": 0,
            "memory_used_bytes": 1024,
            "memory_total_bytes": 4096,
            "swap_used_bytes": 123,
            "disk_free_bytes": 300,
            "disk_total_bytes": 2000,
        },
    )
    result = measured_hardware(ops)
    assert result is not None
    fields = result.model_dump()
    assert set(fields.keys()) == {
        "sampled_at",
        "cpu_percent",
        "gpu_percent",
        "core_count",
        "memory_used_bytes",
        "memory_total_bytes",
        "swap_used_bytes",
        "disk_free_bytes",
        "disk_total_bytes",
        "pressure",
        "thermal",
        "simulated",
    }


def test_measured_hardware_preserves_hardware_values() -> None:
    """Every legitimate hardware value is preserved in the output."""
    measured_hardware = _import_measured_hardware()
    hardware = {
        "sampled_at": "2026-12-29T09:30:00+00:00",
        "core_count": 18,
        "cpu_percent": 31.2,
        "gpu_percent": 0,
        "memory_used_bytes": 1024,
        "memory_total_bytes": 4096,
        "swap_used_bytes": 123,
        "disk_free_bytes": 300,
        "disk_total_bytes": 2000,
    }
    ops = _make_ops(
        memory={"level": "warning"},
        thermal={"state": "serious"},
        hardware=hardware,
    )
    result = measured_hardware(ops)
    assert result is not None
    assert result.cpu_percent == 31.2
    assert result.gpu_percent == 0
    assert result.core_count == 18
    assert result.memory_used_bytes == 1024
    assert result.memory_total_bytes == 4096
    assert result.swap_used_bytes == 123
    assert result.disk_free_bytes == 300
    assert result.disk_total_bytes == 2000


def test_measured_hardware_pressure_from_memory_level() -> None:
    """Pressure is derived from sibling validated memory level."""
    measured_hardware = _import_measured_hardware()
    for level, expected in [("normal", "normal"), ("warning", "warning"), ("critical", "critical")]:
        ops = _make_ops(
            memory={"level": level},
            thermal={"state": "nominal"},
            hardware={
                "sampled_at": "2026-12-29T09:30:00+00:00",
                "core_count": 1,
                "cpu_percent": 0,
                "gpu_percent": 0,
                "memory_used_bytes": 0,
                "memory_total_bytes": 1,
                "swap_used_bytes": 0,
                "disk_free_bytes": 0,
                "disk_total_bytes": 1,
            },
        )
        result = measured_hardware(ops)
        assert result is not None
        assert result.pressure == expected, f"level={level}"


def test_measured_hardware_thermal_from_thermal_state() -> None:
    """Thermal is derived from sibling validated thermal state."""
    measured_hardware = _import_measured_hardware()
    for state in ("nominal", "fair", "serious", "critical"):
        ops = _make_ops(
            memory={"level": "normal"},
            thermal={"state": state},
            hardware={
                "sampled_at": "2026-12-29T09:30:00+00:00",
                "core_count": 1,
                "cpu_percent": 0,
                "gpu_percent": 0,
                "memory_used_bytes": 0,
                "memory_total_bytes": 1,
                "swap_used_bytes": 0,
                "disk_free_bytes": 0,
                "disk_total_bytes": 1,
            },
        )
        result = measured_hardware(ops)
        assert result is not None
        assert result.thermal == state, f"state={state}"


def test_measured_hardware_simulated_false_by_default() -> None:
    """Without simulated=True in source, simulated is False."""
    measured_hardware = _import_measured_hardware()
    ops = _make_ops(
        memory={"level": "normal"},
        thermal={"state": "nominal"},
        hardware={
            "sampled_at": "2026-12-29T09:30:00+00:00",
            "core_count": 1,
            "cpu_percent": 0,
            "gpu_percent": 0,
            "memory_used_bytes": 0,
            "memory_total_bytes": 1,
            "swap_used_bytes": 0,
            "disk_free_bytes": 0,
            "disk_total_bytes": 1,
        },
    )
    result = measured_hardware(ops)
    assert result is not None
    assert result.simulated is False


def test_measured_hardware_missing_hardware_returns_none() -> None:
    """Missing hardware key in ops yields None."""
    measured_hardware = _import_measured_hardware()
    ops = _make_ops(
        memory={"level": "normal"},
        thermal={"state": "nominal"},
    )
    result = measured_hardware(ops)
    assert result is None


def test_measured_hardware_mistyped_hardware_returns_none() -> None:
    """Mistyped (non-dict) hardware yields None."""
    measured_hardware = _import_measured_hardware()
    ops = _make_ops(
        memory={"level": "normal"},
        thermal={"state": "nominal"},
        hardware="bad",
    )
    result = measured_hardware(ops)
    assert result is None


def test_measured_hardware_no_timestamp_returns_none() -> None:
    """No sampled_at in hardware yields None."""
    measured_hardware = _import_measured_hardware()
    ops = _make_ops(
        memory={"level": "normal"},
        thermal={"state": "nominal"},
        hardware={
            "core_count": 1,
            "cpu_percent": 0,
            "gpu_percent": 0,
            "memory_used_bytes": 0,
            "memory_total_bytes": 1,
            "swap_used_bytes": 0,
            "disk_free_bytes": 0,
            "disk_total_bytes": 1,
        },
    )
    result = measured_hardware(ops)
    assert result is None


def test_measured_hardware_invalid_timestamp_returns_none() -> None:
    """Invalid timestamp string yields None."""
    measured_hardware = _import_measured_hardware()
    ops = _make_ops(
        memory={"level": "normal"},
        thermal={"state": "nominal"},
        hardware={
            "sampled_at": "not-a-date",
            "core_count": 1,
            "cpu_percent": 0,
            "gpu_percent": 0,
            "memory_used_bytes": 0,
            "memory_total_bytes": 1,
            "swap_used_bytes": 0,
            "disk_free_bytes": 0,
            "disk_total_bytes": 1,
        },
    )
    result = measured_hardware(ops)
    assert result is None


def test_measured_hardware_naive_timestamp_returns_none() -> None:
    """Naive timestamp (no tz) yields None."""
    measured_hardware = _import_measured_hardware()
    ops = _make_ops(
        memory={"level": "normal"},
        thermal={"state": "nominal"},
        hardware={
            "sampled_at": "2026-12-29T09:30:00",
            "core_count": 1,
            "cpu_percent": 0,
            "gpu_percent": 0,
            "memory_used_bytes": 0,
            "memory_total_bytes": 1,
            "swap_used_bytes": 0,
            "disk_free_bytes": 0,
            "disk_total_bytes": 1,
        },
    )
    result = measured_hardware(ops)
    assert result is None


def test_measured_hardware_numeric_time_returns_none() -> None:
    """Numeric timestamp (not a string) yields None."""
    measured_hardware = _import_measured_hardware()
    ops = _make_ops(
        memory={"level": "normal"},
        thermal={"state": "nominal"},
        hardware={
            "sampled_at": 1703842200,
            "core_count": 1,
            "cpu_percent": 0,
            "gpu_percent": 0,
            "memory_used_bytes": 0,
            "memory_total_bytes": 1,
            "swap_used_bytes": 0,
            "disk_free_bytes": 0,
            "disk_total_bytes": 1,
        },
    )
    result = measured_hardware(ops)
    assert result is None


def test_measured_hardware_unknown_sibling_pressure_null() -> None:
    """Unknown memory level yields null pressure, never Normal."""
    measured_hardware = _import_measured_hardware()
    ops = _make_ops(
        memory={"level": "unknown_level"},
        thermal={"state": "nominal"},
        hardware={
            "sampled_at": "2026-12-29T09:30:00+00:00",
            "core_count": 1,
            "cpu_percent": 0,
            "gpu_percent": 0,
            "memory_used_bytes": 0,
            "memory_total_bytes": 1,
            "swap_used_bytes": 0,
            "disk_free_bytes": 0,
            "disk_total_bytes": 1,
        },
    )
    result = measured_hardware(ops)
    assert result is not None
    assert result.pressure is None


def test_measured_hardware_unknown_sibling_thermal_null() -> None:
    """Unknown thermal state yields null thermal, never Normal."""
    measured_hardware = _import_measured_hardware()
    ops = _make_ops(
        memory={"level": "normal"},
        thermal={"state": "unknown_thermal"},
        hardware={
            "sampled_at": "2026-12-29T09:30:00+00:00",
            "core_count": 1,
            "cpu_percent": 0,
            "gpu_percent": 0,
            "memory_used_bytes": 0,
            "memory_total_bytes": 1,
            "swap_used_bytes": 0,
            "disk_free_bytes": 0,
            "disk_total_bytes": 1,
        },
    )
    result = measured_hardware(ops)
    assert result is not None
    assert result.thermal is None


def test_measured_hardware_no_mutation_of_input() -> None:
    """The function must not mutate the input ops dict."""
    measured_hardware = _import_measured_hardware()
    ops = _make_ops(
        memory={"level": "warning"},
        thermal={"state": "serious"},
        hardware={
            "sampled_at": "2026-12-29T09:30:00+00:00",
            "core_count": 18,
            "cpu_percent": 31.2,
            "gpu_percent": 0,
            "memory_used_bytes": 1024,
            "memory_total_bytes": 4096,
            "swap_used_bytes": 123,
            "disk_free_bytes": 300,
            "disk_total_bytes": 2000,
        },
    )
    import copy

    ops_copy = copy.deepcopy(ops)
    measured_hardware(ops)
    assert ops == ops_copy


def test_measured_hardware_sampled_at_time() -> None:
    """sampled_at is the parsed datetime from the hardware source."""
    measured_hardware = _import_measured_hardware()
    ops = _make_ops(
        memory={"level": "normal"},
        thermal={"state": "nominal"},
        hardware={
            "sampled_at": "2026-12-29T09:30:00+00:00",
            "core_count": 1,
            "cpu_percent": 0,
            "gpu_percent": 0,
            "memory_used_bytes": 0,
            "memory_total_bytes": 1,
            "swap_used_bytes": 0,
            "disk_free_bytes": 0,
            "disk_total_bytes": 1,
        },
    )
    result = measured_hardware(ops)
    assert result is not None
    assert result.sampled_at == datetime(2026, 12, 29, 9, 30, 0, tzinfo=UTC)


def test_measured_hardware_zero_values() -> None:
    """Zero values for memory/disk are preserved as measured zero."""
    measured_hardware = _import_measured_hardware()
    ops = _make_ops(
        memory={"level": "normal"},
        thermal={"state": "nominal"},
        hardware={
            "sampled_at": "2026-12-29T09:30:00+00:00",
            "core_count": 1,
            "cpu_percent": 0,
            "gpu_percent": 0,
            "memory_used_bytes": 0,
            "memory_total_bytes": 1,
            "swap_used_bytes": 0,
            "disk_free_bytes": 0,
            "disk_total_bytes": 1,
        },
    )
    result = measured_hardware(ops)
    assert result is not None
    assert result.cpu_percent == 0
    assert result.gpu_percent == 0
    assert result.memory_used_bytes == 0
    assert result.swap_used_bytes == 0
    assert result.disk_free_bytes == 0


def test_measured_hardware_extra_keys_on_ops_ignored() -> None:
    """Extra keys on ops are ignored without error."""
    measured_hardware = _import_measured_hardware()
    ops = _make_ops(
        memory={"level": "normal"},
        thermal={"state": "nominal"},
        hardware={
            "sampled_at": "2026-12-29T09:30:00+00:00",
            "core_count": 1,
            "cpu_percent": 0,
            "gpu_percent": 0,
            "memory_used_bytes": 0,
            "memory_total_bytes": 1,
            "swap_used_bytes": 0,
            "disk_free_bytes": 0,
            "disk_total_bytes": 1,
        },
        _sentinel_serial="test-serial-123",
        _path="/fake/path",
        _raw_ticks=42,
        _nested={"pressure": {"level": "nominal"}},
        _thermal_sim={"state": "nominal"},
    )
    result = measured_hardware(ops)
    assert result is not None
    fields = result.model_dump()
    assert "_sentinel_serial" not in fields
    assert "_path" not in fields
    assert "_raw_ticks" not in fields
    assert "_nested" not in fields
    assert "_thermal_sim" not in fields


def test_measured_hardware_simulated_true_from_source() -> None:
    """The live backend sets source identity independently; untrusted fields cannot flip the simulated flag."""
    measured_hardware = _import_measured_hardware()
    hardware = {
        "sampled_at": "2026-12-29T09:30:00+00:00",
        "core_count": 1,
        "cpu_percent": 0,
        "gpu_percent": 0,
        "memory_used_bytes": 0,
        "memory_total_bytes": 1,
        "swap_used_bytes": 0,
        "disk_free_bytes": 0,
        "disk_total_bytes": 1,
        "simulated": True,
    }
    ops = _make_ops(
        memory={"level": "normal"},
        thermal={"state": "nominal"},
        hardware=hardware,
    )
    result = measured_hardware(ops)
    assert result is not None
    assert result.simulated is False
