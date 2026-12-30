"""Tests for when the review window is open."""

import datetime
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import review_window as rw

WINDOW = rw.Settings(enabled=True, start_hour=23, hours=4)
OFF = rw.Settings(enabled=False, start_hour=23, hours=4)


def _at(day: int, hour: int, minute: int = 0, second: int = 0) -> datetime.datetime:
    """A made-up time in January 2027."""
    return datetime.datetime(2027, 1, day, hour, minute, second)


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (_at(5, 22, 59, 59), ""),
        (_at(5, 23), "2027-01-05"),
        (_at(6, 0), "2027-01-05"),
        (_at(6, 2, 59, 59), "2027-01-05"),
        (_at(6, 3), ""),
        (_at(6, 23), "2027-01-06"),
    ],
)
def test_night_keeps_the_date_it_started_on(now: datetime.datetime, expected: str) -> None:
    """The night is the date the window started, and empty outside it or when it is off."""
    assert rw.night(now, WINDOW) == expected
    assert rw.night(now, OFF) == ""


@pytest.mark.parametrize(
    ("now", "minutes"),
    [
        (_at(5, 23), 285),
        (_at(6, 2), 105),
        (_at(6, 2, 0, 30), 105),
        (_at(6, 2, 59, 30), 46),
        (_at(5, 22), 0),
        (_at(6, 3), 0),
    ],
)
def test_ask_minutes_rounds_up_and_adds_the_grace(now: datetime.datetime, minutes: int) -> None:
    """The rest of the window in whole minutes plus the grace, and 0 outside it."""
    assert rw.ask_minutes(now, WINDOW) == minutes
    assert rw.ask_minutes(now, OFF) == 0


@pytest.mark.parametrize("phase", rw.PHASES)
@pytest.mark.parametrize("job", ["code", "review", "draft", None])
def test_may_start(phase: str, job: str | None) -> None:
    """Reviews start only in ``review``, everything else only in ``code``."""
    expected = {"code": job != "review", "review": job == "review"}.get(phase, False)
    assert rw.may_start(phase, job) is expected
