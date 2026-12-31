"""Pressure edges: swap bounds, pressure labels and watchdog note."""

import math
from unittest.mock import Mock

import pytest

from control_center.backends.mock.world import build_world
from control_center.backends.ops.status import OpsStatus
from control_center.events import EventBus


@pytest.mark.parametrize(
    "level,expected_status,expected_label",
    [
        ("normal", "healthy", "Normal"),
        ("warning", "attention", "Warning"),
        ("critical", "problem", "Critical"),
    ],
)
def test_pressure_labels(level: str, expected_status: str, expected_label: str) -> None:
    """Spec: each level maps to the correct pressure status and label."""
    client = Mock()
    client.call.return_value = {"memory": {"level": level, "swap_gb": 16}}
    world = build_world(EventBus(), live=True)
    status = OpsStatus(world, client).system().pressure
    assert status.status == expected_status
    assert status.label == expected_label


@pytest.mark.parametrize(
    "memory,expected_status,expected_label,expected_level",
    [
        ({}, "neutral", "not measured yet", "normal"),
        ({"level": "x"}, "neutral", "not measured yet", "normal"),
        ({"level": ["normal"]}, "neutral", "not measured yet", "normal"),
    ],
)
def test_pressure_unknown_level(
    memory: dict,
    expected_status: str,
    expected_label: str,
    expected_level: str,
) -> None:
    """Spec: missing or unknown level gives neutral pressure and normal level."""
    client = Mock()
    client.call.return_value = {"memory": memory}
    world = build_world(EventBus(), live=True)
    system = OpsStatus(world, client).system()
    assert system.pressure.status == expected_status
    assert system.pressure.label == expected_label
    assert system.pressure_level == expected_level


@pytest.mark.parametrize(
    "swap_gb,expected",
    [
        (math.nan, "not measured yet"),
        (math.inf, "not measured yet"),
        (-math.inf, "not measured yet"),
        (9007199254740992, "not measured yet"),
        (9007199254740991, "9007199254740991 GB · alert at 2 GB"),
        (None, "not measured yet"),
        (True, "not measured yet"),
        ("2", "not measured yet"),
        (-0.5, "not measured yet"),
        (0, "0 GB · alert at 2 GB"),
        (2.5, "2.5 GB · alert at 2 GB"),
    ],
)
def test_swap_bounds(swap_gb, expected: str) -> None:
    """Spec: swap_gb outside safe range or NaN/inf yields 'not measured yet'."""
    client = Mock()
    client.call.return_value = {"memory": {"level": "normal", "swap_gb": swap_gb}}
    world = build_world(EventBus(), live=True)
    assert OpsStatus(world, client).system().swap == expected


def test_thermal_note() -> None:
    """Spec: thermal.note is exactly the watchdog cadence string."""
    client = Mock()
    client.call.return_value = {"memory": {"level": "normal", "swap_gb": 16}}
    world = build_world(EventBus(), live=True)
    assert (
        OpsStatus(world, client).system().thermal.note
        == "The watchdog checks every 20 seconds by default."
    )
