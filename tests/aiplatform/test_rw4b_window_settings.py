"""Tests for the review window's settings file."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import review_window as rw

GOOD: dict[str, object] = {"enabled": True, "start_hour": 23, "hours": 4}


def test_good_settings_are_read() -> None:
    """Every value of a good file is used, up to both ends of each range."""
    assert rw.parse_settings(json.dumps(GOOD)) == rw.Settings(True, 23, 4)
    low = json.dumps({"enabled": False, "start_hour": 0, "hours": 1})
    assert rw.parse_settings(low) == rw.Settings(False, 0, 1)
    assert rw.parse_settings(json.dumps({**GOOD, "hours": 5})) == rw.Settings(True, 23, 5)


@pytest.mark.parametrize(
    "change",
    [
        {"extra": 1},
        {"enabled": 1},
        {"start_hour": True},
        {"start_hour": 24},
        {"start_hour": -1},
        {"hours": 0},
        {"hours": 6},
        {"hours": 4.0},
        {"hours": True},
        {"hours": "4"},
    ],
)
def test_a_wrong_value_turns_the_window_off(change: dict[str, object]) -> None:
    """One wrong value gives the default settings, which are off."""
    assert rw.parse_settings(json.dumps({**GOOD, **change})) == rw.Settings()


@pytest.mark.parametrize("key", ["enabled", "start_hour", "hours"])
def test_a_missing_key_turns_the_window_off(key: str) -> None:
    """A file without one of the keys gives the default settings."""
    text = json.dumps({k: v for k, v in GOOD.items() if k != key})
    assert rw.parse_settings(text) == rw.Settings()


@pytest.mark.parametrize("text", ["", "[]", "null", "{", "[" * 100_000])
def test_text_that_is_no_object_turns_the_window_off(text: str) -> None:
    """Text that is not a JSON object never raises."""
    assert rw.parse_settings(text) == rw.Settings()
