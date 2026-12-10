"""Tests for ThermalLadder (spec 8.11.4)."""

from datetime import UTC, datetime, timedelta

from aiplatform.operations.resources import ThermalLadder

T = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def feed(ladder: ThermalLadder, state: str, start: datetime, seconds: int) -> tuple[str, datetime]:
    """Feed ``state`` every 30 s from ``start`` for ``seconds``; return the step and next time."""
    step, now = ladder.step, start
    for i in range(seconds // 30 + 1):
        now = start + timedelta(seconds=30 * i)
        step = ladder.observe(state, now)
    return step, now + timedelta(seconds=30)


def test_fresh_ladder_nominal():
    """Fresh ladder is nominal; 600 s of fair stays nominal."""
    ladder = ThermalLadder()
    assert ladder.step == "nominal"
    step, _ = feed(ladder, "fair", T, 600)
    assert step == "nominal"


def test_serious_hold_time():
    """90 s of serious gives nominal; 120 s gives serious."""
    ladder = ThermalLadder()
    step, _ = feed(ladder, "serious", T, 90)
    assert step == "nominal"
    step, _ = feed(ladder, "serious", T + timedelta(seconds=120), 0)
    assert step == "serious"


def test_critical():
    """120 s of critical gives critical."""
    ladder = ThermalLadder()
    step, _ = feed(ladder, "critical", T, 120)
    assert step == "critical"


def test_calm_hold_from_critical():
    """From critical, 600 s nominal gives serious, then 600 s more gives nominal."""
    ladder = ThermalLadder()
    feed(ladder, "critical", T, 120)
    assert ladder.step == "critical"
    step, _ = feed(ladder, "nominal", T + timedelta(seconds=120), 600)
    assert step == "serious"
    later = T + timedelta(seconds=120) + timedelta(seconds=600) + timedelta(seconds=30)
    step, _ = feed(ladder, "nominal", later, 600)
    assert step == "nominal"


def test_unknown_state_ignored():
    """Observe with unknown state returns current step and changes nothing."""
    ladder = ThermalLadder()
    result = ladder.observe("hot", T)
    assert result == "nominal"
    assert ladder.step == "nominal"


def test_serious_minutes():
    """Four serious readings 30 s apart give 2.0 minutes for the day."""
    ladder = ThermalLadder()
    feed(ladder, "serious", T, 90)
    assert ladder.serious_minutes == {"2026-12-10": 2.0}
