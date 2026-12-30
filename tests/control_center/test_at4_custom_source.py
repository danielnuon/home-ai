"""One synthetic test that the gate respects a custom queue export in live mode."""

import json
from pathlib import Path

import pytest

from control_center.backends.gate import bridge as bridge_module
from control_center.backends.gate.bridge import GateBridge
from control_center.contract.today import AlertAction
from control_center.wiring import build_mock_backends


def test_custom_export_ignores_default_and_acknowledges(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It shows only the custom export's alert and hides it after acknowledging."""
    fallback = tmp_path / "fallback.json"
    fallback.write_text(
        json.dumps(
            {
                "attention": [
                    {
                        "id": "alert-default",
                        "title": "Default",
                        "detail": "",
                        "since": "2026-01-05T12:00:00+00:00",
                        "page": "jobs",
                    }
                ]
            }
        )
    )
    custom = tmp_path / "chosen.json"
    custom.write_text(
        json.dumps(
            {
                "attention": [
                    {
                        "id": "alert-picked",
                        "title": "Picked",
                        "detail": "",
                        "since": "2026-01-05T12:00:00+00:00",
                        "page": "jobs",
                    }
                ]
            }
        )
    )
    state = tmp_path / "state.json"

    monkeypatch.setattr(bridge_module, "EXPORT_PATH", fallback)
    monkeypatch.setattr(bridge_module, "STORE", state)

    def no_op(self: GateBridge) -> None:
        """A no-op that replaces _sync_passkeys so no socket is touched."""
        pass

    monkeypatch.setattr(GateBridge, "_sync_passkeys", no_op)

    backends, _ = build_mock_backends(
        tmp_path / "fake.sock", "mock", live=True, queue_export=custom
    )

    assert [alert.id for alert in backends.gate.alerts()] == ["alert-picked"]

    backends.gate.alert_action("alert-picked", AlertAction(action="acknowledge"))
    assert [alert.id for alert in backends.gate.alerts()] == []
    assert state.exists()

    assert fallback.read_text() == json.dumps(
        {
            "attention": [
                {
                    "id": "alert-default",
                    "title": "Default",
                    "detail": "",
                    "since": "2026-01-05T12:00:00+00:00",
                    "page": "jobs",
                }
            ]
        }
    )
    assert custom.read_text() == json.dumps(
        {
            "attention": [
                {
                    "id": "alert-picked",
                    "title": "Picked",
                    "detail": "",
                    "since": "2026-01-05T12:00:00+00:00",
                    "page": "jobs",
                }
            ]
        }
    )
