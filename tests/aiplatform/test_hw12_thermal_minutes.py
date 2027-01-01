"""Count hot minutes using the watchdog sampling interval."""

from datetime import UTC, datetime, timedelta

import pytest

from aiplatform.operations.heartbeat import Heartbeat
from aiplatform.operations.monitor import Monitor, MonitorConfig
from aiplatform.operations.sensors import Readings
from tests.aiplatform.conftest import RecordingAudit

T0 = datetime(2026, 6, 15, 12, 0, 0, tzinfo=UTC)


def _make_readings(thermal: str) -> Readings:
    """Return synthetic readings with the given thermal state."""
    return Readings(thermal=thermal, drives=())


def test_six_serious_ticks_at_20_s_gives_two_minutes() -> None:
    """Six 20-second serious ticks represent 2 minutes."""
    audit = RecordingAudit()
    monitor = Monitor(
        audit, Heartbeat(lambda: None), MonitorConfig(heartbeat_enabled=lambda: False)
    )
    for i in range(6):
        now = T0 + timedelta(seconds=i * 20)
        monitor.tick(_make_readings("serious"), now)
    ladder = monitor.ladder
    day = T0.date().isoformat()
    assert ladder.serious_minutes[day] == pytest.approx(2.0)
    assert monitor.status(T0 + timedelta(seconds=119))["thermal"]["serious_minutes_today"] == 2


def test_four_critical_ticks_at_15_s_gives_one_minute() -> None:
    """Four critical ticks at a 15-second configuration represent 1 minute."""
    audit = RecordingAudit()
    monitor = Monitor(
        audit,
        Heartbeat(lambda: None),
        MonitorConfig(heartbeat_enabled=lambda: False, interval_s=15.0),
    )
    for i in range(4):
        now = T0 + timedelta(seconds=i * 15)
        monitor.tick(_make_readings("critical"), now)
    day = T0.date().isoformat()
    assert monitor.ladder.serious_minutes[day] == pytest.approx(1.0)
    assert monitor.status(T0 + timedelta(seconds=59))["thermal"]["serious_minutes_today"] == 1


def test_nominal_and_fair_add_zero() -> None:
    """Nominal and fair add zero."""
    audit = RecordingAudit()
    monitor = Monitor(
        audit, Heartbeat(lambda: None), MonitorConfig(heartbeat_enabled=lambda: False)
    )
    for thermal in ("nominal", "fair"):
        monitor.tick(_make_readings(thermal), T0)
    day = T0.date().isoformat()
    assert monitor.ladder.serious_minutes.get(day, 0.0) == 0.0
