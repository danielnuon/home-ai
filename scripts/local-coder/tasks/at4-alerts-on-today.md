---
id: at4-alerts-on-today
kind: feature
risk: R2
priority: 4
steps: 20
minutes: 20
data_class: public
depends_on: [at3-queue-alerts]
allowed_paths:
  - src/control_center/backends/gate/bridge.py
  - src/control_center/build.py
  - tests/control_center/test_page_sources.py
  - tests/control_center/test_at4_alerts_on_today.py
  - docs/STATUS.md
checks:
  - python -m pytest -q tests/control_center/test_at4_alerts_on_today.py tests/control_center/test_page_sources.py tests/control_center/test_gate_bridge.py tests/control_center/test_gate_bridge_cards.py tests/control_center/test_shell_routes.py tests/control_center/test_live_data.py
  - ruff check src/control_center/backends/gate/bridge.py src/control_center/build.py tests/control_center/test_page_sources.py tests/control_center/test_at4_alerts_on_today.py
  - ruff format --check src/control_center/backends/gate/bridge.py src/control_center/build.py tests/control_center/test_page_sources.py tests/control_center/test_at4_alerts_on_today.py
  - mypy --follow-imports=silent src/control_center/backends/gate/bridge.py
  - pydoclint src/control_center/backends/gate/bridge.py
  - mypy --follow-imports=silent src/control_center/build.py
  - pydoclint src/control_center/build.py
---
# Brain: show the alerts on Today

## Goal
The installed Brain's Today page can already draw alerts, but its gate backend had none of its own. Now it shows the queue's. The work below is finished and tested: apply it exactly and change nothing else. Never write a file named in the script as a whole.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

from pathlib import Path

EDITS = [
    (
        "src/control_center/backends/gate/bridge.py",
        r"""from control_center.backends.gate import cards
""",
        r"""from control_center.backends.gate import cards
from control_center.backends.local_queue import EXPORT_PATH
""",
    ),
    (
        "src/control_center/backends/gate/bridge.py",
        r"""from control_center.backends.mock.world import MockWorld
""",
        r"""from control_center.backends.mock.world import MockWorld
from control_center.backends.queue_alerts import STORE, QueueAlerts
""",
    ),
    (
        "src/control_center/backends/gate/bridge.py",
        r"""    StepUpProof,
)

DECIDED_KEPT""",
        r"""    StepUpProof,
)
from control_center.contract.today import Alert, AlertAction

DECIDED_KEPT""",
    ),
    (
        "src/control_center/backends/gate/bridge.py",
        r'''    def __init__(self, world: MockWorld, client: GateClient) -> None:
        """Use `client` for the gate and `world` for everything later phases own."""
        super().__init__(world)
''',
        r'''    def __init__(
        self, world: MockWorld, client: GateClient, *, alerts: QueueAlerts | None = None
    ) -> None:
        """Use `client` for the gate and `world` for everything later phases own.

        `alerts` are Today's; by default the ones in the local queue's export.
        """
        super().__init__(world)
        self._alerts = alerts or QueueAlerts(EXPORT_PATH, STORE, world.clock)
''',
    ),
    (
        "src/control_center/backends/gate/bridge.py",
        r"""    # Plumbing -----------------------------------------------------------------------------
""",
        r'''    # Today's alerts -----------------------------------------------------------------------

    def alerts(self) -> list[Alert]:
        """What the local queue says needs the Owner and they have not put aside."""
        return self._alerts.alerts()

    def alert_action(self, alert_id: str, action: AlertAction) -> Alert:
        """Acknowledge, snooze or reopen one of them, then refresh open Today pages."""
        changed = self._alerts.act(alert_id, action)
        self._world.bus.changed("today")
        return changed

    # Plumbing -----------------------------------------------------------------------------
''',
    ),
    (
        "src/control_center/build.py",
        r"""            "gate.alerts",  # alerts are not in the v2 Today rollup
            "gate.alert_action",
""",
        r"""""",
    ),
    (
        "tests/control_center/test_page_sources.py",
        r"""    assert "the alerts" not in today  # no_phase sources are not named
""",
        r"""    assert "the alerts" not in today  # real sources are not named
""",
    ),
    (
        "docs/STATUS.md",
        r"""- Today: alerts (not in the v2 Today rollup).
""",
        r"""""",
    ),
    (
        "docs/STATUS.md",
        r"""  (`attention.py`) and show it as Today's alerts (`queue_alerts.py`). The queue
  exports the rows (`at1`, `at2`, `at2t`); nothing shows them yet.
""",
        r"""  (`attention.py`) and show it as Today's alerts (`queue_alerts.py`). The queue
  exports the rows (`at1`, `at2`, `at2t`), and Today shows them with acknowledge and snooze
  (`at3`, `at4`).
""",
    ),
]
for name, old, new in EDITS:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, name
    path.write_text(text.replace(old, new), encoding="utf-8")
```

## Step 2
Write tests/control_center/test_at4_alerts_on_today.py with this text.
```python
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
```

## Step 3
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
