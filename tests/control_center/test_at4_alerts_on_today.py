"""The installed Brain's Today shows the queue's alerts and acts on them (at4)."""

import json
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from aiplatform.approval_gate.client import GateRefusedError
from control_center import build
from control_center.app import create_app
from control_center.backends.errors import NotFoundError
from control_center.backends.gate import bridge as bridge_module
from control_center.backends.gate.bridge import GateBridge
from control_center.backends.mock.world import MockWorld, build_world
from control_center.backends.protocols import Backends
from control_center.backends.queue_alerts import QueueAlerts
from control_center.contract.today import AlertAction
from control_center.events import EventBus
from control_center.page_sources import is_real
from control_center.wiring import build_mock_backends
from tests.control_center.conftest import make_config

NOON = datetime(2026, 1, 5, 12, tzinfo=UTC)
API = "/api/v1"


class NoGate:
    """A gate that answers nothing: alerts must not need it."""

    def call(self, op: str, **_fields: Any) -> Any:
        """Refuse every request."""
        raise GateRefusedError("unknown", op)


@pytest.fixture
def world() -> MockWorld:
    """An empty (live) world at noon."""
    return build_world(EventBus(), lambda: NOON, live=True)


@pytest.fixture
def alerts(tmp_path: Path) -> QueueAlerts:
    """Two alerts the queue reports, on made-up files."""
    rows = [
        {
            "id": name,
            "title": "Work stopped",
            "detail": "",
            "since": NOON.isoformat(),
            "page": "jobs",
        }
        for name in ("idea-1", "idea-2")
    ]
    export = tmp_path / "queue.json"
    export.write_text(json.dumps({"attention": rows}))
    return QueueAlerts(export, tmp_path / "alerts.json", lambda: NOON)


@pytest.fixture
def bridge(world: MockWorld, alerts: QueueAlerts) -> GateBridge:
    """Brain's gate backend with those alerts."""
    return GateBridge(world, NoGate(), alerts=alerts)  # type: ignore[arg-type]


@pytest.fixture
def installed() -> Backends:
    """What the mini runs, with sockets nobody answers."""
    nowhere = Path("/nonexistent")
    backends, _ = build_mock_backends(
        nowhere / "gate.sock", "standin", live=True, ops_socket=nowhere / "ops.sock"
    )
    return backends


@pytest.fixture
def client(bridge: GateBridge) -> Iterator[TestClient]:
    """Brain on live data and an unreachable gate, signed in, with those alerts."""
    config = replace(
        make_config(dev_identity=False, owner_login="owner@example.com"),
        backends="gate",
        gate_socket=Path("/nonexistent/gate.sock"),
        data="live",
    )
    app = create_app(config)
    app.state.backends = replace(app.state.backends, gate=bridge)
    with TestClient(app, headers={"Tailscale-User-Login": "owner@example.com"}) as browser:
        browser.headers["X-CSRF-Token"] = browser.get(f"{API}/session").json()["csrf_token"]
        yield browser


def test_acknowledging_hides_it_and_tells_open_pages(world: MockWorld, bridge: GateBridge) -> None:
    """It leaves the list, and open pages are told that Today changed."""
    assert [alert.id for alert in bridge.alerts()] == ["idea-1", "idea-2"]
    before = world.bus.last_id
    done = bridge.alert_action("idea-1", AlertAction(action="acknowledge"))
    assert (done.id, done.state) == ("idea-1", "acknowledged")
    assert [alert.id for alert in bridge.alerts()] == ["idea-2"]
    [event] = world.bus.replay_after(before)
    assert "today" in json.dumps(event.payload)


def test_an_unknown_alert_announces_nothing(world: MockWorld, bridge: GateBridge) -> None:
    """Refused by the alerts themselves, and no page reloads for it."""
    before = world.bus.last_id
    with pytest.raises(NotFoundError):
        bridge.alert_action("idea-3", AlertAction(action="snooze"))
    assert world.bus.last_id == before


def test_the_route_acts_on_the_queue_alerts(client: TestClient, bridge: GateBridge) -> None:
    """Snoozing over HTTP works on the installed Brain; an unknown alert is a 404."""
    done = client.post(f"{API}/alerts/idea-1/action", json={"action": "snooze"})
    assert (done.status_code, done.json()["state"]) == (200, "snoozed")
    assert [alert.id for alert in bridge.alerts()] == ["idea-2"]
    missing = client.post(f"{API}/alerts/idea-3/action", json={"action": "snooze"})
    assert missing.status_code == 404
    assert missing.json()["error"] != "not_built"


def test_the_installed_files(world: MockWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without other alerts, the bridge reads the queue's export and keeps Brain's own store."""
    made: list[tuple[Any, ...]] = []
    monkeypatch.setattr(bridge_module, "QueueAlerts", lambda *paths: made.append(paths))
    GateBridge(world, NoGate())  # type: ignore[arg-type]
    export = Path("/var/aiplatform/localqueue/queue.json")
    store = Path("/var/lib/aiplatform/portal/alerts.json")
    assert made == [(export, store, world.clock)]


def test_the_installed_page_counts_them_as_real(installed: Backends) -> None:
    """Neither the alerts nor their buttons are held back any more."""
    states = build.derive(installed)
    for source in ("gate.alerts", "gate.alert_action"):
        assert is_real(installed, source)
        assert source not in build.area_for("/alerts").no_phase
    assert states.refusal("POST", "/alerts/x/action") is None
    assert states.refusal("GET", "/today") is None
