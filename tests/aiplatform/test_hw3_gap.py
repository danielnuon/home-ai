"""Tests for hardware gap handling in Monitor (gap, restart, interrupted ticks).

Valid pairs yield nonzero CPU; missing samples drop hardware; after a gap
the next valid tick has no CPU until its partner; restarts behave like the
first tick; hardware never changes degraded modes; thermal and memory
alarms still apply alongside hardware.
"""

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


def _readings_with_hardware(
    ticks: tuple[int, int, int, int],
    now: datetime | None = None,
    **kwargs: object,
) -> tuple[Readings, datetime]:
    """Build a Readings with hardware and return it with the time."""
    now = now or _now()
    return (
        Readings(
            thermal="nominal",
            hardware=HostSample(ticks=ticks, **kwargs),  # type: ignore[arg-type]
        ),
        now,
    )


def test_valid_pair_yields_nonzero_cpu() -> None:
    """A valid pair of ticks produces a nonzero cpu_percent."""
    monitor = _make_monitor()
    now1 = _now()
    now2 = now1.replace(minute=1)
    readings1, _ = _readings_with_hardware((100, 100, 300, 400), now1)
    readings2, _ = _readings_with_hardware((150, 150, 350, 400), now2)
    monitor.tick(readings1, now=now1)
    result = monitor.tick(readings2, now=now2)
    assert result["hardware"] is not None
    assert result["hardware"]["cpu_percent"] is not None
    assert result["hardware"]["cpu_percent"] > 0


def test_missing_sample_drops_hardware() -> None:
    """A tick without hardware sets hardware to None."""
    monitor = _make_monitor()
    now1 = _now()
    now2 = now1.replace(minute=1)
    readings1, _ = _readings_with_hardware((100, 200, 300, 400), now1)
    readings2 = Readings(thermal="nominal")
    monitor.tick(readings1, now=now1)
    result = monitor.tick(readings2, now=now2)
    assert result["hardware"] is None


def test_after_gap_no_cpu_until_partner() -> None:
    """After a missing sample the next valid tick has no cpu_percent."""
    monitor = _make_monitor()
    now1 = _now()
    now2 = now1.replace(minute=1)
    now3 = now1.replace(minute=2)
    readings1, _ = _readings_with_hardware((100, 100, 300, 400), now1)
    readings_gap = Readings(thermal="nominal")
    readings3, _ = _readings_with_hardware((150, 150, 350, 400), now3)
    monitor.tick(readings1, now=now1)
    monitor.tick(readings_gap, now=now2)
    result = monitor.tick(readings3, now=now3)
    assert result["hardware"] is not None
    assert result["hardware"]["cpu_percent"] is None


def test_restart_has_no_cpu() -> None:
    """A new Monitor after a restart has no cpu_percent on first tick."""
    now1 = _now()
    now2 = now1.replace(minute=1)
    readings1, _ = _readings_with_hardware((100, 100, 300, 400), now1)
    readings2, _ = _readings_with_hardware((150, 150, 350, 400), now2)
    monitor = _make_monitor()
    monitor.tick(readings1, now=now1)
    monitor.tick(readings2, now=now2)
    # New monitor (restart)
    monitor2 = _make_monitor()
    now3 = now1.replace(minute=2)
    readings3, _ = _readings_with_hardware((200, 200, 400, 400), now3)
    result = monitor2.tick(readings3, now=now3)
    assert result["hardware"] is not None
    assert result["hardware"]["cpu_percent"] is None


def test_interrupted_ticks_none_has_no_cpu() -> None:
    """A tick with ticks=None produces no cpu_percent."""
    monitor = _make_monitor()
    now1 = _now()
    now2 = now1.replace(minute=1)
    readings1, _ = _readings_with_hardware((100, 100, 300, 400), now1)
    readings2 = Readings(
        thermal="nominal",
        hardware=HostSample(ticks=None),
    )
    monitor.tick(readings1, now=now1)
    result = monitor.tick(readings2, now=now2)
    assert result["hardware"] is not None
    assert result["hardware"]["cpu_percent"] is None


def test_no_previous_hardware_no_nonnull_hardware() -> None:
    """With no previous hardware the status has no non-null hardware."""
    monitor = _make_monitor()
    now = _now()
    readings = Readings(thermal="nominal")
    result = monitor.tick(readings, now=now)
    assert result["hardware"] is None


def test_hardware_does_not_change_degraded_modes() -> None:
    """Returned CPU/GPU never change the degraded modes."""
    monitor = _make_monitor()
    now1 = _now()
    now2 = now1.replace(minute=1)
    readings1 = Readings(
        thermal="nominal",
        memory="normal",
        hardware=HostSample(ticks=(100, 100, 300, 400)),
    )
    readings2 = Readings(
        thermal="nominal",
        memory="normal",
        hardware=HostSample(ticks=(150, 150, 350, 400)),
    )
    monitor.tick(readings1, now=now1)
    result = monitor.tick(readings2, now=now2)
    assert result["degraded"] == {}


def test_critical_thermal_applies_with_hardware() -> None:
    """Genuine critical thermal alarms still apply alongside hardware."""
    monitor = _make_monitor()
    now1 = _now()
    now3 = now1.replace(minute=6)
    # Tick critical twice with > 2 min gap to trigger the ladder
    monitor.tick(
        Readings(thermal="critical", hardware=HostSample(ticks=(100, 100, 300, 400))),
        now=now1,
    )
    readings = Readings(
        thermal="critical",
        hardware=HostSample(ticks=(150, 150, 350, 400)),
    )
    result = monitor.tick(readings, now=now3)
    assert "thermal_critical" in result["degraded"]


def test_memory_alarm_applies_with_hardware() -> None:
    """Genuine memory alarms still apply alongside hardware."""
    monitor = _make_monitor()
    now = _now()
    readings = Readings(
        memory="critical",
        thermal="nominal",
        hardware=HostSample(ticks=(100, 200, 300, 400)),
    )
    result = monitor.tick(readings, now=now)
    assert "memory_critical" in result["degraded"]


def test_gap_and_restart_no_cpu() -> None:
    """After a gap followed by restart the cpu_percent is None."""
    now1 = _now()
    now2 = now1.replace(minute=1)
    now3 = now1.replace(minute=2)
    readings1, _ = _readings_with_hardware((100, 100, 300, 400), now1)
    readings2 = Readings(thermal="nominal")
    monitor = _make_monitor()
    monitor.tick(readings1, now=now1)
    monitor.tick(readings2, now=now2)
    # Restart with valid hardware after gap
    monitor2 = _make_monitor()
    readings3, _ = _readings_with_hardware((150, 150, 350, 400), now3)
    result = monitor2.tick(readings3, now=now3)
    assert result["hardware"] is not None
    assert result["hardware"]["cpu_percent"] is None


def test_gpu_percent_preserved_after_gap() -> None:
    """GPU percent remains in the snapshot after a gap."""
    monitor = _make_monitor()
    now1 = _now()
    now2 = now1.replace(minute=1)
    now3 = now1.replace(minute=2)
    readings1, _ = _readings_with_hardware((100, 100, 300, 400), now1, gpu_percent=50.0)
    readings_gap = Readings(thermal="nominal")
    readings3, _ = _readings_with_hardware((150, 150, 350, 400), now3, gpu_percent=60.0)
    monitor.tick(readings1, now=now1)
    monitor.tick(readings_gap, now=now2)
    result = monitor.tick(readings3, now=now3)
    assert result["hardware"] is not None
    assert result["hardware"]["gpu_percent"] == 60.0
    assert result["hardware"]["cpu_percent"] is None


def test_multiple_gaps_reset_each_time() -> None:
    """Each gap resets the ability to compute cpu_percent."""
    monitor = _make_monitor()
    now1 = _now()
    now2 = now1.replace(minute=1)
    now3 = now1.replace(minute=2)
    now4 = now1.replace(minute=3)
    now5 = now1.replace(minute=4)
    readings1, _ = _readings_with_hardware((100, 100, 300, 400), now1)
    readings2, _ = _readings_with_hardware((125, 125, 325, 400), now2)
    readings_gap = Readings(thermal="nominal")
    readings4, _ = _readings_with_hardware((150, 150, 350, 400), now4)
    readings5, _ = _readings_with_hardware((175, 175, 375, 400), now5)
    monitor.tick(readings1, now=now1)
    result2 = monitor.tick(readings2, now=now2)
    assert result2["hardware"]["cpu_percent"] is not None
    monitor.tick(readings_gap, now=now3)
    result4 = monitor.tick(readings4, now=now4)
    assert result4["hardware"]["cpu_percent"] is None
    result5 = monitor.tick(readings5, now=now5)
    assert result5["hardware"]["cpu_percent"] is not None
    assert result5["hardware"]["cpu_percent"] > 0


def test_hardware_does_not_affect_degraded_with_critical_thermal() -> None:
    """Critical thermal degraded mode is unaffected by hardware presence."""
    monitor = _make_monitor()
    now1 = _now()
    now3 = now1.replace(minute=6)
    # Tick critical twice with > 2 min gap to trigger the ladder
    monitor.tick(
        Readings(thermal="critical", hardware=HostSample(ticks=(100, 100, 300, 400))),
        now=now1,
    )
    readings = Readings(
        thermal="critical",
        hardware=HostSample(ticks=(150, 150, 350, 400), core_count=8),
    )
    result = monitor.tick(readings, now=now3)
    degraded = result["degraded"]
    assert "thermal_critical" in degraded


def test_hardware_does_not_affect_degraded_with_critical_memory() -> None:
    """Memory critical degraded mode is unaffected by hardware presence."""
    monitor = _make_monitor()
    now = _now()
    readings = Readings(
        memory="critical",
        thermal="nominal",
        hardware=HostSample(ticks=(100, 200, 300, 400), core_count=8),
    )
    result = monitor.tick(readings, now=now)
    degraded = result["degraded"]
    assert "memory_critical" in degraded
