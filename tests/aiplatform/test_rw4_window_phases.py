"""Tests for next_phase in review_window."""

import datetime
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import review_window as rw

INSIDE = datetime.datetime(2026, 1, 5, 2, 0)
OUTSIDE = datetime.datetime(2026, 1, 5, 12, 0)
ON = rw.Settings(enabled=True, start_hour=1, hours=4)


def facts(**changes: object) -> rw.Facts:
    """Facts inside the window with nothing going on, with changes."""
    base: dict[str, object] = {
        "now": INSIDE,
        "update": False,
        "running": 0,
        "window_open": False,
        "waiting": False,
        "last_night": "",
    }
    return rw.Facts(**(base | changes))  # type: ignore[arg-type]


@pytest.mark.parametrize("update", [True, False])
@pytest.mark.parametrize("waiting", [True, False])
@pytest.mark.parametrize("start", rw.PHASES)
def test_no_phase_gets_stuck(start: str, waiting: bool, update: bool) -> None:
    """After the window's end, every phase reaches code or restart within eight steps."""
    phase, window_open = start, True
    for _ in range(8):
        if phase == "leaving":
            window_open = False  # the queue asked the worker to swap back
        now = facts(now=OUTSIDE, update=update, waiting=waiting, window_open=window_open)
        phase = rw.next_phase(phase, now, ON)
    assert phase == ("restart" if update or start == "restart" else "code")


@pytest.mark.parametrize(
    "phase,changes,expected",
    [
        ("code", {"update": True}, "restart"),
        ("code", {"window_open": True}, "review"),
        ("code", {"waiting": True}, "closing"),
        ("code", {"waiting": True, "last_night": "2026-01-05"}, "code"),
        ("code", {"waiting": True, "last_night": "2026-01-04"}, "closing"),
        ("code", {"now": OUTSIDE}, "code"),
        ("code", {"now": OUTSIDE, "waiting": True}, "code"),
        ("code", {"now": OUTSIDE, "waiting": True, "last_night": "2026-01-04"}, "code"),
        ("code", {}, "code"),
        ("closing", {"update": True}, "restart"),
        ("closing", {"waiting": True, "now": OUTSIDE}, "code"),
        ("closing", {"waiting": False}, "code"),
        ("closing", {"waiting": True, "running": 1}, "closing"),
        ("closing", {"waiting": True}, "opening"),
        ("opening", {"window_open": True}, "review"),
        ("opening", {}, "code"),
        ("review", {}, "code"),
        ("review", {"window_open": True, "update": True, "waiting": True}, "leaving"),
        ("review", {"window_open": True, "waiting": True, "now": OUTSIDE}, "leaving"),
        ("review", {"window_open": True}, "leaving"),
        ("review", {"window_open": True, "running": 1}, "review"),
        ("review", {"window_open": True, "waiting": True}, "review"),
        ("leaving", {}, "code"),
        ("leaving", {"running": 1}, "leaving"),
        ("leaving", {"window_open": True}, "leaving"),
        ("restart", {}, "restart"),
        ("restart", {"waiting": True, "window_open": True}, "restart"),
    ],
)
def test_rules(phase: str, changes: dict, expected: str) -> None:
    """Each phase with its changes produces the expected next phase."""
    assert rw.next_phase(phase, facts(**changes), ON) == expected


def test_unknown_phase_raises() -> None:
    """Phase 'other' raises ValueError."""
    with pytest.raises(ValueError, match="unknown phase 'other'"):
        rw.next_phase("other", facts(), ON)
