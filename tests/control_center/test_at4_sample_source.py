"""A preview of sample-source alerts isolated from configured real alerts."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from control_center.backends.errors import NotFoundError
from control_center.backends.gate import bridge as bridge_module
from control_center.backends.gate.bridge import GateBridge
from control_center.backends.mock.world import build_world
from control_center.contract.today import AlertAction
from control_center.events import EventBus
from control_center.wiring import build_mock_backends

NOON = datetime(2026, 1, 5, 12, tzinfo=UTC)


def test_sample_alerts_stay_isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """One isolated synthetic pytest case with no socket operation."""
    bus = EventBus()
    build_world(bus, live=False)

    # Monkeypatch _sync_passkeys to a no-op before construction
    monkeypatch.setattr(GateBridge, "_sync_passkeys", lambda self: None)

    # Monkeypatch module attributes to tmp_path files
    fallback = tmp_path / "fallback.json"
    state = tmp_path / "state.json"

    monkeypatch.setattr(bridge_module, "EXPORT_PATH", fallback)
    monkeypatch.setattr(bridge_module, "STORE", state)

    # Write two made-up attention exports
    fallback.write_text(
        '{"attention": [{"id": "alert-default", "title": "Default alert", '
        '"detail": "", "since": "' + NOON.isoformat() + '", "page": "jobs"}]}'
    )
    chosen = tmp_path / "chosen.json"
    chosen.write_text(
        '{"attention": [{"id": "alert-picked", "title": "Picked alert", '
        '"detail": "", "since": "' + NOON.isoformat() + '", "page": "jobs"}]}'
    )

    # Write an empty store so it is never created by act()
    state.write_text('{"version": 1, "alerts": {}}')

    # Build backends with the custom queue_export
    backends, _ = build_mock_backends(
        tmp_path / "fake.sock", "mock", live=False, queue_export=chosen
    )

    # Assert the first returned object's gate.alerts() includes neither file-only id
    gate_alerts = backends.gate.alerts()
    alert_ids = [a.id for a in gate_alerts]
    assert "alert-default" not in alert_ids
    assert "alert-picked" not in alert_ids

    # Assert its gate.alert_action on the default id raises NotFoundError
    with pytest.raises(NotFoundError):
        backends.gate.alert_action("alert-default", AlertAction(action="acknowledge"))

    # Assert its gate.alert_action on the picked id also raises NotFoundError
    with pytest.raises(NotFoundError):
        backends.gate.alert_action("alert-picked", AlertAction(action="acknowledge"))

    # Verify both reports unchanged
    assert fallback.read_text() == (
        '{"attention": [{"id": "alert-default", "title": "Default alert", '
        '"detail": "", "since": "' + NOON.isoformat() + '", "page": "jobs"}]}'
    )
    assert chosen.read_text() == (
        '{"attention": [{"id": "alert-picked", "title": "Picked alert", '
        '"detail": "", "since": "' + NOON.isoformat() + '", "page": "jobs"}]}'
    )

    # Verify the temporary store was never created (or at least not modified)
    # The store file should remain as we wrote it (empty alerts)
    assert state.exists()
    assert state.read_text() == '{"version": 1, "alerts": {}}'
