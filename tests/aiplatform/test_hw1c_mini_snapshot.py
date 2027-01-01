"""Offline tests for HostSample and snapshot in mini_usage."""

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime

import pytest

from aiplatform.operations.mini_usage import HostSample, snapshot


def _make_ticks(
    user: int = 1_000_000,
    system: int = 500_000,
    idle: int = 10_000_000,
    nice: int = 100_000,
) -> tuple[int, int, int, int]:
    return (user, system, idle, nice)


def _make_sample(
    ticks: tuple[int, int, int, int] | None = None,
    core_count: int | None = None,
    gpu_percent: float | None = None,
    memory_used_bytes: int | None = None,
    memory_total_bytes: int | None = None,
    swap_used_bytes: int | None = None,
    disk_free_bytes: int | None = None,
    disk_total_bytes: int | None = None,
) -> HostSample:
    return HostSample(
        ticks=ticks,
        core_count=core_count,
        gpu_percent=gpu_percent,
        memory_used_bytes=memory_used_bytes,
        memory_total_bytes=memory_total_bytes,
        swap_used_bytes=swap_used_bytes,
        disk_free_bytes=disk_free_bytes,
        disk_total_bytes=disk_total_bytes,
    )


# -- HostSample basic tests --


def test_hostsample_defaults():
    """HostSample fields default to None."""
    sample = HostSample()
    assert sample.ticks is None
    assert sample.core_count is None
    assert sample.gpu_percent is None
    assert sample.memory_used_bytes is None
    assert sample.memory_total_bytes is None
    assert sample.swap_used_bytes is None
    assert sample.disk_free_bytes is None
    assert sample.disk_total_bytes is None


def test_hostsample_frozen():
    """HostSample is immutable (frozen)."""
    sample = HostSample()
    with pytest.raises(FrozenInstanceError):
        sample.core_count = 4


def test_hostsample_named_fields():
    """HostSample fields are accessible by name."""
    sample = HostSample(core_count=8)
    assert sample.core_count == 8
    assert sample.ticks is None


# -- snapshot output keys --


def test_snapshot_output_keys():
    """snapshot returns exactly the expected keys."""
    now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
    current = _make_sample(
        ticks=_make_ticks(),
        core_count=8,
        gpu_percent=42.5,
        memory_used_bytes=1_000_000_000,
        memory_total_bytes=8_000_000_000,
        swap_used_bytes=500_000_000,
        disk_free_bytes=10_000_000_000,
        disk_total_bytes=100_000_000_000,
    )
    result = snapshot(None, current, now)
    expected_keys = {
        "core_count",
        "gpu_percent",
        "memory_used_bytes",
        "memory_total_bytes",
        "swap_used_bytes",
        "disk_free_bytes",
        "disk_total_bytes",
        "cpu_percent",
        "sampled_at",
    }
    assert set(result.keys()) == expected_keys


# -- exact output values --


def test_snapshot_exact_values():
    """snapshot copies current fields and computes cpu_percent."""
    now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
    prev = _make_sample(ticks=_make_ticks(1_000_000, 500_000, 10_000_000, 100_000))
    curr = _make_sample(ticks=_make_ticks(2_000_000, 600_000, 10_000_000, 150_000))
    result = snapshot(prev, curr, now)

    assert result["core_count"] is None
    assert result["gpu_percent"] is None
    assert result["memory_used_bytes"] is None
    assert result["memory_total_bytes"] is None
    assert result["swap_used_bytes"] is None
    assert result["disk_free_bytes"] is None
    assert result["disk_total_bytes"] is None

    assert result["cpu_percent"] == pytest.approx(100.0, rel=0.01)

    assert result["sampled_at"] == "2025-01-01T12:00:00+00:00"


# -- correct CPU delta --


def test_snapshot_cpu_delta_correct():
    """CPU percent is computed from tick deltas correctly."""
    now = datetime(2025, 1, 1, tzinfo=UTC)
    prev = _make_sample(ticks=_make_ticks(1_000_000, 1_000_000, 1_000_000, 1_000_000))
    curr = _make_sample(ticks=_make_ticks(2_000_000, 2_000_000, 2_000_000, 2_000_000))
    result = snapshot(prev, curr, now)
    assert result["cpu_percent"] == pytest.approx(75.0, rel=0.01)


# -- first CPU missing --


def test_snapshot_first_cpu_missing():
    """When there is no previous sample, cpu_percent is None."""
    now = datetime(2025, 1, 1, tzinfo=UTC)
    curr = _make_sample(ticks=_make_ticks())
    result = snapshot(None, curr, now)
    assert result["cpu_percent"] is None


# -- unmodified sample time with offset --


def test_snapshot_sampled_at_with_offset():
    """sampled_at preserves the exact datetime with timezone offset."""
    now = datetime(2025, 6, 15, 14, 30, 45, tzinfo=UTC)
    current = _make_sample()
    result = snapshot(None, current, now)
    assert result["sampled_at"] == "2025-06-15T14:30:45+00:00"


# -- zeros --


def test_snapshot_zeros_preserved():
    """Real zeros are preserved (not confused with None)."""
    now = datetime(2025, 1, 1, tzinfo=UTC)
    current = _make_sample(
        core_count=0,
        gpu_percent=0.0,
        memory_used_bytes=0,
        memory_total_bytes=0,
        swap_used_bytes=0,
        disk_free_bytes=0,
        disk_total_bytes=0,
    )
    result = snapshot(None, current, now)
    assert result["core_count"] == 0
    assert result["gpu_percent"] == 0.0
    assert result["memory_used_bytes"] == 0
    assert result["memory_total_bytes"] == 0
    assert result["swap_used_bytes"] == 0
    assert result["disk_free_bytes"] == 0
    assert result["disk_total_bytes"] == 0


# -- no previous-value fallback --


def test_snapshot_no_previous_fallback():
    """Only previous.ticks is used; other previous fields are ignored."""
    now = datetime(2025, 1, 1, tzinfo=UTC)
    prev = _make_sample(
        ticks=_make_ticks(1_000_000, 1_000_000, 1_000_000, 1_000_000),
        core_count=999,
        gpu_percent=99.9,
        memory_used_bytes=9_000_000_000,
    )
    curr = _make_sample(
        ticks=_make_ticks(2_000_000, 2_000_000, 2_000_000, 2_000_000),
        core_count=8,
        gpu_percent=42.5,
        memory_used_bytes=1_000_000_000,
    )
    result = snapshot(prev, curr, now)
    assert result["core_count"] == 8
    assert result["gpu_percent"] == 42.5
    assert result["memory_used_bytes"] == 1_000_000_000


# -- no raw ticks --


def test_snapshot_no_raw_ticks():
    """The output dict must not contain a 'ticks' key."""
    now = datetime(2025, 1, 1, tzinfo=UTC)
    current = _make_sample(ticks=_make_ticks())
    result = snapshot(None, current, now)
    assert "ticks" not in result


# -- unknown None vs real zero --


def test_snapshot_unknown_none_preserved():
    """None values from current are kept as None in the output."""
    now = datetime(2025, 1, 1, tzinfo=UTC)
    current = _make_sample(core_count=None, gpu_percent=None)
    result = snapshot(None, current, now)
    assert result["core_count"] is None
    assert result["gpu_percent"] is None


# -- all fields populated --


def test_snapshot_all_fields_populated():
    """snapshot with all fields set returns every field."""
    now = datetime(2025, 1, 1, tzinfo=UTC)
    current = _make_sample(
        ticks=_make_ticks(1_000_000, 500_000, 10_000_000, 100_000),
        core_count=16,
        gpu_percent=75.3,
        memory_used_bytes=2_000_000_000,
        memory_total_bytes=16_000_000_000,
        swap_used_bytes=1_000_000_000,
        disk_free_bytes=50_000_000_000,
        disk_total_bytes=200_000_000_000,
    )
    result = snapshot(None, current, now)
    assert result["core_count"] == 16
    assert result["gpu_percent"] == 75.3
    assert result["memory_used_bytes"] == 2_000_000_000
    assert result["memory_total_bytes"] == 16_000_000_000
    assert result["swap_used_bytes"] == 1_000_000_000
    assert result["disk_free_bytes"] == 50_000_000_000
    assert result["disk_total_bytes"] == 200_000_000_000
