"""Tests for recovery after CPU counter reset and status time pinning (spec 12.4)."""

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


def test_status_later_keeps_sampled_at() -> None:
    """status(later) keeps the tick's sampled_at but time matches later."""
    monitor = _make_monitor()
    tick_time = datetime(2026, 1, 15, 10, 0, 0, tzinfo=UTC)
    later_time = datetime(2026, 1, 15, 10, 5, 0, tzinfo=UTC)
    readings = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(100, 200, 300, 400), core_count=4),
    )
    monitor.tick(readings, now=tick_time)
    status = monitor.status(now=later_time)
    assert status["time"] == later_time.isoformat(timespec="seconds")
    assert status["hardware"]["sampled_at"] == tick_time.isoformat(timespec="seconds")


def test_status_across_midnight() -> None:
    """status across midnight keeps sampled_at but time matches midnight."""
    monitor = _make_monitor()
    tick_time = datetime(2026, 1, 15, 23, 59, 30, tzinfo=UTC)
    later_time = datetime(2026, 1, 16, 0, 0, 10, tzinfo=UTC)
    readings = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(100, 200, 300, 400), core_count=4),
    )
    monitor.tick(readings, now=tick_time)
    status = monitor.status(now=later_time)
    assert status["time"] == later_time.isoformat(timespec="seconds")
    assert status["hardware"]["sampled_at"] == tick_time.isoformat(timespec="seconds")


def test_counter_reset_clears_hardware() -> None:
    """Counter reset sets hardware to None without exception."""
    monitor = _make_monitor()
    now1 = datetime(2026, 1, 15, 10, 0, 0, tzinfo=UTC)
    now2 = datetime(2026, 1, 15, 10, 0, 30, tzinfo=UTC)
    readings1 = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(100, 100, 300, 400)),
    )
    readings2 = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(50, 100, 300, 400)),
    )
    monitor.tick(readings1, now=now1)
    hw1 = monitor.tick(readings2, now=now2)
    assert hw1["hardware"] is None


def test_counter_reset_thermal_still_critical() -> None:
    """Thermal ladder still observes critical after counter reset."""
    monitor = _make_monitor()
    now1 = datetime(2026, 1, 15, 10, 0, 0, tzinfo=UTC)
    now2 = datetime(2026, 1, 15, 10, 2, 0, tzinfo=UTC)
    now3 = datetime(2026, 1, 15, 10, 4, 0, tzinfo=UTC)
    readings1 = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(100, 100, 300, 400)),
    )
    readings2 = Readings(
        thermal="critical",
        hardware=HostSample(ticks=(50, 100, 300, 400)),
    )
    readings3 = Readings(
        thermal="critical",
        hardware=HostSample(ticks=(150, 200, 350, 450)),
    )
    monitor.tick(readings1, now=now1)
    monitor.tick(readings2, now=now2)
    monitor.tick(readings3, now=now3)
    assert monitor.ladder.step == "critical"


def test_counter_reset_next_valid_cpu_percent() -> None:
    """Next valid pair after reset reports expected CPU busy percent."""
    monitor = _make_monitor()
    now1 = datetime(2026, 1, 15, 10, 0, 0, tzinfo=UTC)
    now2 = datetime(2026, 1, 15, 10, 0, 30, tzinfo=UTC)
    now3 = datetime(2026, 1, 15, 10, 1, 0, tzinfo=UTC)
    readings1 = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(100, 100, 300, 400)),
    )
    readings2 = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(50, 100, 300, 400)),
    )
    readings3 = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(150, 200, 350, 450)),
    )
    monitor.tick(readings1, now=now1)
    monitor.tick(readings2, now=now2)
    result = monitor.tick(readings3, now=now3)
    hw = result["hardware"]
    assert hw is not None
    assert hw["cpu_percent"] == 83.3


def test_all_four_counters_positive_then_reset() -> None:
    """Tick with positive four counters, reset, then recover."""
    monitor = _make_monitor()
    now1 = datetime(2026, 1, 15, 10, 0, 0, tzinfo=UTC)
    now2 = datetime(2026, 1, 15, 10, 2, 0, tzinfo=UTC)
    now3 = datetime(2026, 1, 15, 10, 4, 0, tzinfo=UTC)
    readings1 = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=(100, 200, 300, 400)),
    )
    readings2 = Readings(
        thermal="critical",
        hardware=HostSample(ticks=(50, 150, 200, 300)),
    )
    readings3 = Readings(
        thermal="critical",
        hardware=HostSample(ticks=(200, 300, 400, 500)),
    )
    monitor.tick(readings1, now=now1)
    result2 = monitor.tick(readings2, now=now2)
    assert result2["hardware"] is None
    monitor.tick(readings3, now=now3)
    assert monitor.ladder.step == "critical"
    hw3 = monitor.status(now=now3)["hardware"]
    assert hw3 is not None
    assert hw3["cpu_percent"] == 71.4
