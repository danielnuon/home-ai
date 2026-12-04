"""Brain on the real approval gate (`BRAIN_BACKENDS=gate`): Phase 4's exit criteria end to end.

Brain talks to a real gate over a real Unix socket, as the `aiportal` account, and the passkey
is a virtual WebAuthn authenticator making real signatures (spec 24.4, OI-10).
"""

import dataclasses
import json
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aiplatform import ipc
from aiplatform.approval_gate.server import GateServer
from control_center.app import create_app
from tests.aiplatform.gate_fixtures import World, build_world
from tests.control_center.conftest import make_config

API = "/api/v1"
OWNER = {"Tailscale-User-Login": "owner@example.com"}


@pytest.fixture
def sock_dir() -> Iterator[Path]:
    """A short directory for the gate's socket."""
    path = Path(tempfile.mkdtemp(prefix="aip-", dir="/tmp"))
    yield path
    shutil.rmtree(path, ignore_errors=True)


@pytest.fixture
def world(sock_dir: Path) -> World:
    """A real gate with no passkey yet, served to the `aiportal` account."""
    world = build_world(sock_dir)
    server = ipc.JsonLineServer(
        sock_dir / "gate.sock", GateServer(world.gate, lambda _uid: "aiportal").handle
    )
    server.start_in_thread()
    return world


@pytest.fixture
def brain(world: World, sock_dir: Path) -> Iterator[TestClient]:
    """Brain in gate mode, signed in as the Owner with a session open."""
    config = dataclasses.replace(
        make_config(dev_identity=False, owner_login="owner@example.com"),
        backends="gate",
        gate_socket=sock_dir / "gate.sock",
    )
    del world
    with TestClient(create_app(config), headers=OWNER) as client:
        client.headers["X-CSRF-Token"] = client.get(f"{API}/session").json()["csrf_token"]
        yield client


def enroll(brain: TestClient, world: World, desk_code: str | None) -> int:
    """Register `world.device` through Brain; return the status code."""
    options = brain.post(f"{API}/security/passkeys/options").json()
    credential = {"id": world.device.id, "response": world.device.create(options["public_key"])}
    body = {"name": "Phone", "credential": json.dumps(credential), "desk_code": desk_code}
    return brain.post(f"{API}/security/passkeys", json=body).status_code


def step_up(brain: TestClient, world: World) -> dict[str, str]:
    """A real WebAuthn step-up through Brain; the header to send with the gated request."""
    challenge = brain.post(f"{API}/step-up/challenge").json()
    answer = world.device.get(challenge["public_key"])
    assertion = json.dumps({"id": world.device.id, "response": answer})
    proof = brain.post(
        f"{API}/step-up/verify",
        json={"challenge": challenge["challenge"], "assertion": assertion},
    ).json()["proof"]
    return {"X-Step-Up": proof}


def test_first_passkey_through_brain_needs_the_desk_code(brain: TestClient, world: World) -> None:
    """Exit criterion: the first passkey enrolls only with a valid one-time desk code."""
    assert brain.post(f"{API}/security/passkeys/options").json()["needs_desk_code"] is True
    assert enroll(brain, world, None) == 422
    assert enroll(brain, world, "WRNG-CODE-0000") == 422
    assert enroll(brain, world, world.gate.desk_code()) == 200
    names = [p["name"] for p in brain.get(f"{API}/security").json()["passkeys"]]
    assert names == ["Phone"]


def test_security_page_shows_the_gates_passkeys_not_the_mock_seed(
    brain: TestClient, world: World
) -> None:
    """A fresh gate has no passkey, so Security lists none and the sheet asks for the desk code."""
    assert brain.get(f"{API}/security").json()["passkeys"] == []
    assert brain.post(f"{API}/security/passkeys/options").json()["needs_desk_code"] is True
    assert enroll(brain, world, world.gate.desk_code()) == 200
    assert [p["name"] for p in brain.get(f"{API}/security").json()["passkeys"]] == ["Phone"]


def test_loosening_a_setting_needs_a_passkey_in_brain(brain: TestClient, world: World) -> None:
    """Exit criterion: loosening a setting needs a step-up; tightening takes one tap."""
    enroll(brain, world, world.gate.desk_code())
    url = f"{API}/settings/budget.voice"
    refused = brain.put(url, json={"value": "10"})
    assert refused.status_code == 403
    assert brain.put(url, json={"value": "10"}, headers=step_up(brain, world)).status_code == 200
    assert world.gate.settings.value("budget.voice") == "10"
    assert brain.put(url, json={"value": "5"}).status_code == 200
    history = brain.get(f"{API}/settings").json()["settings"]
    voice = next(s for s in history if s["key"] == "budget.voice")
    assert voice["value"] == "5"
    assert [h["new"] for h in voice["history"]][:2] == ["5", "10"]


def test_kill_switch_through_brain(brain: TestClient, world: World) -> None:
    """Stop all is one tap; resuming needs the passkey; the gate holds the state."""
    enroll(brain, world, world.gate.desk_code())
    assert brain.post(f"{API}/platform/stop").json()["stopped"] is True
    assert world.gate.is_stopped(None)
    assert brain.post(f"{API}/platform/resume").status_code == 403
    resumed = brain.post(f"{API}/platform/resume", headers=step_up(brain, world))
    assert resumed.json()["stopped"] is False
    assert not world.gate.is_stopped(None)


def test_replayed_step_up_is_refused_by_the_gate(brain: TestClient, world: World) -> None:
    """25.1 Control Center: a replayed passkey assertion and a reused proof are refused."""
    enroll(brain, world, world.gate.desk_code())
    header = step_up(brain, world)
    url = f"{API}/settings/budget.voice"
    assert brain.put(url, json={"value": "10"}, headers=header).status_code == 200
    assert brain.put(url, json={"value": "20"}, headers=header).status_code == 403


def test_other_gated_actions_spend_a_real_proof(brain: TestClient, world: World) -> None:
    """Actions later phases own still need a passkey the gate checks (here, a restart)."""
    enroll(brain, world, world.gate.desk_code())
    url = f"{API}/services/audit-logger/restart"
    assert brain.post(url, headers={"X-Step-Up": "made-up"}).status_code == 403
    assert brain.post(url, headers=step_up(brain, world)).status_code == 204
    assert list(world.control_dir.glob("*.json"))


def test_non_owner_is_refused_before_the_gate(brain: TestClient) -> None:
    """Exit criterion: only the Owner's tailnet identity reaches Brain at all."""
    answer = brain.get(f"{API}/platform", headers={"Tailscale-User-Login": "guest@example.com"})
    assert answer.status_code == 403
