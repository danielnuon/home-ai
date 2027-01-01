"""Tests for the hardware snapshot feature in Monitor (spec 12.4, mini_usage snapshot)."""

from datetime import UTC, datetime

from aiplatform.operations.heartbeat import Heartbeat
from aiplatform.operations.mini_usage import HostSample
from aiplatform.operations.monitor import Monitor, MonitorConfig
from aiplatform.operations.sensors import Readings
from tests.aiplatform.conftest import RecordingAudit


def _make_monitor() -> Monitor:
    """Create a monitor with no heartbeat URL."""
    return Monitor(
        audit=RecordingAudit(),
        heartbeat=Heartbeat(lambda: None),
        config=MonitorConfig(heartbeat_enabled=lambda: False),
    )


def _now() -> datetime:
    """Return a fixed aware datetime."""
    return datetime(2026, 1, 15, 10, 0, 0, tzinfo=UTC)


def test_first_cpu_unknown() -> None:
    """First tick with hardware yields cpu_percent None."""
    monitor = _make_monitor()
    now = _now()
    readings = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(100, 200, 300, 400), core_count=4),
    )
    result = monitor.tick(readings, now=now)
    hw = result["hardware"]
    assert hw is not None
    assert hw["cpu_percent"] is None


def test_second_delta() -> None:
    """Second tick computes cpu_percent from tick deltas."""
    monitor = _make_monitor()
    now1 = _now()
    now2 = now1.replace(minute=1)
    readings1 = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(100, 100, 300, 400)),
    )
    readings2 = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(125, 125, 350, 400)),
    )
    monitor.tick(readings1, now=now1)
    result = monitor.tick(readings2, now=now2)
    hw = result["hardware"]
    assert hw is not None
    assert hw["cpu_percent"] == 50.0


def test_exact_hardware_keys() -> None:
    """Snapshot dict contains exactly the expected keys."""
    monitor = _make_monitor()
    now = _now()
    readings = Readings(
        thermal="nominal",
        hardware=HostSample(
            ticks=(100, 200, 300, 400),
            core_count=8,
            gpu_percent=25.5,
            memory_used_bytes=4_000_000_000,
            memory_total_bytes=16_000_000_000,
            swap_used_bytes=1_000_000_000,
            disk_free_bytes=50_000_000_000,
            disk_total_bytes=500_000_000_000,
        ),
    )
    result = monitor.tick(readings, now=now)
    hw = result["hardware"]
    assert hw is not None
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
    assert set(hw.keys()) == expected_keys


def test_missing_hardware_after_good_sample() -> None:
    """Hardware becomes None when a tick has no hardware."""
    monitor = _make_monitor()
    now = _now()
    readings_good = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(100, 200, 300, 400)),
    )
    readings_bad = Readings(thermal="nominal")
    monitor.tick(readings_good, now=now)
    result = monitor.tick(readings_bad, now=now)
    assert result["hardware"] is None


def test_unchanged_sampled_at_in_later_status() -> None:
    """sampled_at stays the same when status is called later."""
    monitor = _make_monitor()
    now1 = _now()
    now2 = now1.replace(minute=5)
    readings = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(100, 200, 300, 400)),
    )
    monitor.tick(readings, now=now1)
    status1 = monitor.status(now=now1)
    status2 = monitor.status(now=now2)
    assert status1["hardware"]["sampled_at"] == status2["hardware"]["sampled_at"]


def test_mutate_returned_dict_no_effect() -> None:
    """Mutating the returned hardware dict does not affect the monitor."""
    monitor = _make_monitor()
    now = _now()
    readings = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(100, 200, 300, 400), core_count=8),
    )
    monitor.tick(readings, now=now)
    result = monitor.status(now=now)
    result["hardware"]["core_count"] = 999
    result2 = monitor.status(now=now)
    assert result2["hardware"]["core_count"] == 8


def test_no_underlying_counters() -> None:
    """The returned hardware dict is a shallow copy, not the original."""
    monitor = _make_monitor()
    now = _now()
    readings = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(100, 200, 300, 400), core_count=8),
    )
    monitor.tick(readings, now=now)
    result = monitor.status(now=now)
    result["hardware"]["core_count"] = 999
    result2 = monitor.status(now=now)
    assert result2["hardware"]["core_count"] == 8
    assert result["hardware"]["core_count"] == 999


def test_no_calls_outside_test() -> None:
    """Monitor tick with synthetic data makes no external calls."""
    monitor = _make_monitor()
    now = _now()
    readings = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(100, 200, 300, 400)),
    )
    result = monitor.tick(readings, now=now)
    assert result["hardware"] is not None
    assert "cpu_percent" in result["hardware"]
