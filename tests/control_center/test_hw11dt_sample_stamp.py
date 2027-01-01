"""Tests for OpsStatus.hardware_stamp() returning the hardware sample timestamp."""

from unittest.mock import Mock, call

from control_center.backends.mock.world import build_world
from control_center.backends.ops.status import OpsStatus
from control_center.events import EventBus


def test_valid_sample_returns_iso_timestamp() -> None:
    """A valid hardware sample returns its sampled_at as an ISO string."""
    client = Mock()
    client.call.return_value = {
        "hardware": {"sampled_at": "2026-12-30T04:00:00Z", "cpu_percent": 0.0},
        "other": "MARKER",
    }
    ops = OpsStatus(build_world(EventBus(), live=True), client)
    assert ops.hardware_stamp() == "2026-12-30T04:00:00+00:00"
    client.call.assert_called_once_with("operations.status")


def test_later_sample_returns_its_own_time() -> None:
    """A later valid sample returns its own timestamp, not the previous one."""
    client = Mock()
    client.call.return_value = {"hardware": {"sampled_at": "2026-12-30T05:00:00Z"}}
    ops = OpsStatus(build_world(EventBus(), live=True), client)
    first = ops.hardware_stamp()
    client.call.assert_called_once_with("operations.status")
    client.call.return_value = {"hardware": {"sampled_at": "2026-12-30T06:00:00Z"}}
    second = ops.hardware_stamp()
    assert first == "2026-12-30T05:00:00+00:00"
    assert second == "2026-12-30T06:00:00+00:00"
    assert client.call.call_count == 2
    client.call.return_value = {"other": "MARKER"}
    third = ops.hardware_stamp()
    assert third is None
    assert client.call.call_args_list == [
        call("operations.status"),
        call("operations.status"),
        call("operations.status"),
    ]


def test_missing_hardware_returns_none() -> None:
    """Missing hardware data returns None."""
    client = Mock()
    client.call.return_value = {"other": "MARKER"}
    ops = OpsStatus(build_world(EventBus(), live=True), client)
    assert ops.hardware_stamp() is None
    client.call.assert_called_once_with("operations.status")


def test_malformed_timestamp_returns_none() -> None:
    """A malformed timestamp returns None."""
    client = Mock()
    client.call.return_value = {"hardware": {"sampled_at": "not-a-date"}}
    ops = OpsStatus(build_world(EventBus(), live=True), client)
    assert ops.hardware_stamp() is None
    client.call.assert_called_once_with("operations.status")
