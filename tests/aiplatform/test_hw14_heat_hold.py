"""Tests for ThermalLadder heat-hold behaviour (spec hw14-heat-hold).

Verifies that when readings swing between serious and critical, the ladder
counts time at serious-or-above and at critical separately instead of
restarting a single timer on each state change.
"""

from datetime import UTC, datetime, timedelta

from aiplatform.operations.resources import ThermalLadder

T0 = datetime(2031, 1, 15, 8, 0, tzinfo=UTC)


def feed(ladder: ThermalLadder, state: str, start: datetime, seconds: int) -> tuple[str, datetime]:
    """Feed ``state`` every 30 s from ``start`` for ``seconds``; return step and next time."""
    step, now = ladder.step, start
    for i in range(seconds // 30 + 1):
        now = start + timedelta(seconds=30 * i)
        step = ladder.observe(state, now)
    return step, now + timedelta(seconds=30)


def test_serious_critical_swing() -> None:
    """serious, critical in turn: nominal at 100 s, serious at 120 s."""
    ladder = ThermalLadder()
    # Feed 100 s of alternating serious/critical (every 30 s)
    for i in range(100 // 30 + 1):
        t = T0 + timedelta(seconds=30 * i)
        state = "serious" if i % 2 == 0 else "critical"
        ladder.observe(state, t)
    assert ladder.step == "nominal"

    # Feed two more readings (120 s total)
    ladder.observe("serious", T0 + timedelta(seconds=120))
    assert ladder.step == "serious"


def test_swing_stays_serious_after_30_min() -> None:
    """30 min of serious/critical swing stays serious, never becomes critical."""
    ladder = ThermalLadder()
    for i in range(30 * 60 // 30 + 1):
        t = T0 + timedelta(seconds=30 * i)
        state = "serious" if i % 2 == 0 else "critical"
        ladder.observe(state, t)
    assert ladder.step == "serious"


def test_serious_then_critical() -> None:
    """serious for 60 s, then only critical: serious at 120 s, critical 120 s after first critical."""
    ladder = ThermalLadder()
    # serious at t=0, 30, 60
    for i in range(60 // 30 + 1):
        ladder.observe("serious", T0 + timedelta(seconds=30 * i))
    # After 60 s of serious, step is still nominal (needs 120 s)
    assert ladder.step == "nominal"

    # First critical at t=90
    ladder.observe("critical", T0 + timedelta(seconds=90))
    # _since["serious"] has been T0 for 90 s < 120 s -> no step change
    assert ladder.step == "nominal"

    # At t=120: _since["serious"] has been T0 for 120 s -> step becomes serious
    ladder.observe("critical", T0 + timedelta(seconds=120))
    assert ladder.step == "serious"

    # Continue critical readings; critical fires 120 s after first critical (t=210)
    ladder.observe("critical", T0 + timedelta(seconds=150))
    assert ladder.step == "serious"
    ladder.observe("critical", T0 + timedelta(seconds=180))
    assert ladder.step == "serious"
    # At t=210: 120 s of critical -> step becomes critical
    ladder.observe("critical", T0 + timedelta(seconds=210))
    assert ladder.step == "critical"


def test_fair_reading_resets() -> None:
    """One fair reading at 100 s restarts the 2 min: nominal at 200 s, serious at 240 s."""
    ladder = ThermalLadder()
    # serious from 0 to 90 s
    for i in range(90 // 30 + 1):
        ladder.observe("serious", T0 + timedelta(seconds=30 * i))
    # fair at 100 s (one reading)
    ladder.observe("fair", T0 + timedelta(seconds=100))
    assert ladder.step == "nominal"

    # Feed serious from 120 s to 200 s
    for i in range(4):
        ladder.observe("serious", T0 + timedelta(seconds=120 + 30 * i))
    assert ladder.step == "nominal"

    # At 240 s total (120 s of serious after reset)
    ladder.observe("serious", T0 + timedelta(seconds=240))
    assert ladder.step == "serious"


def test_unknown_state_at_100s() -> None:
    """Unknown state 'hot' at 100 s changes nothing: serious at 120 s."""
    ladder = ThermalLadder()
    # serious from 0 to 90 s
    for i in range(90 // 30 + 1):
        ladder.observe("serious", T0 + timedelta(seconds=30 * i))
    # unknown state at 100 s
    ladder.observe("hot", T0 + timedelta(seconds=100))
    assert ladder.step == "nominal"
    # serious at 120 s
    ladder.observe("serious", T0 + timedelta(seconds=120))
    assert ladder.step == "serious"


def test_only_serious() -> None:
    """Only serious readings: same times (100 and 120) as with the swing."""
    ladder = ThermalLadder()
    step, _ = feed(ladder, "serious", T0, 100)
    assert ladder.step == "nominal"
    step, _ = feed(ladder, "serious", T0 + timedelta(seconds=120), 0)
    assert step == "serious"


def test_critical_to_nominal() -> None:
    """From critical, nominal readings: serious after 10 min, nominal after 20."""
    ladder = ThermalLadder()
    # Get to critical first
    for i in range(120 // 30 + 1):
        ladder.observe("critical", T0 + timedelta(seconds=30 * i))
    assert ladder.step == "critical"

    # Feed nominal for 10 min
    _step, _ = feed(ladder, "nominal", T0 + timedelta(seconds=120), 600)
    assert ladder.step == "serious"

    # Feed nominal for another 10 min (total 20 min from critical)
    _step, _ = feed(ladder, "nominal", T0 + timedelta(seconds=720), 600)
    assert ladder.step == "nominal"
