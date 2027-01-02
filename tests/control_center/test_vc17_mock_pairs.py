"""Tests for rejecting unlisted quick note destinations in the in-memory mock."""

import pytest

from control_center.backends.errors import RefusedError
from control_center.backends.mock.vault import MockVault
from control_center.contract.vault import CaptureRequest


def test_refuses_vehicles_public() -> None:
    """(vehicles, public) is rejected: vehicles is internal only."""
    vault = MockVault()
    snapshot = vault.recent("captures")
    request = CaptureRequest(area="vehicles", cls="public", text="Example")
    with pytest.raises(RefusedError):
        vault.capture(request)
    assert vault.recent("captures") == snapshot


def test_refuses_side_projects_internal() -> None:
    """(side-projects, internal) is rejected: side-projects is public only."""
    vault = MockVault()
    snapshot = vault.recent("captures")
    request = CaptureRequest(area="side-projects", cls="internal", text="Example")
    with pytest.raises(RefusedError):
        vault.capture(request)
    assert vault.recent("captures") == snapshot


def test_refuses_side_projects_public() -> None:
    """(side-projects, public) is rejected: public areas are not capture destinations."""
    vault = MockVault()
    snapshot = vault.recent("captures")
    request = CaptureRequest(area="side-projects", cls="public", text="Example")
    with pytest.raises(RefusedError):
        vault.capture(request)
    assert vault.recent("captures") == snapshot


def test_refuses_missing_area_internal() -> None:
    """(missing-area, internal) is rejected: area does not exist."""
    vault = MockVault()
    snapshot = vault.recent("captures")
    request = CaptureRequest(area="missing-area", cls="internal", text="Example")
    with pytest.raises(RefusedError):
        vault.capture(request)
    assert vault.recent("captures") == snapshot


def test_vehicles_internal_succeeds() -> None:
    """(vehicles, internal) succeeds: area exists and class matches."""
    vault = MockVault()
    request = CaptureRequest(area="vehicles", cls="internal", text="Example")
    result = vault.capture(request)
    assert result.cls == "internal"
    assert result.rel.startswith("captures/")
    recent = vault.recent("captures")
    assert len(recent.notes) == 1
    note = recent.notes[0]
    assert note.rel == result.rel
    assert note.area == "vehicles"
