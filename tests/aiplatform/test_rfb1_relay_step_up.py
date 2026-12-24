"""Browser session relay: turning it on needs a passkey (spec v2 14).

The setting ``browser.session_relay`` is a switch, default ``off``, with
``on_is_loosening`` true.  Proving the rule for the real settings path
and the mock backends.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aiplatform.approval_gate.gate import Ask, GateError
from aiplatform.tool_server.browser_relay import Site, Verdict, check
from control_center.app import create_app
from control_center.config import Config
from tests.aiplatform.gate_fixtures import BRAIN, World, build_world


def _make_config() -> Config:
    """A loopback config with no built front end."""
    return Config(
        backends="mock",
        dev_identity=True,
        owner_login=None,
        host="127.0.0.1",
        port=8406,
        web_dist=Path("/nonexistent"),
    )


@pytest.fixture
def client() -> TestClient:
    """A client with a session open and its CSRF token set on every request."""
    with TestClient(create_app(_make_config())) as test_client:
        token = test_client.get("/api/v1/session").json()["csrf_token"]
        test_client.headers["X-CSRF-Token"] = token
        yield test_client


@pytest.fixture
def world(tmp_path: Path) -> World:
    """A gate with the Owner's phone enrolled."""
    world = build_world(tmp_path)
    world.enroll_first_passkey()
    return world


def test_relay_setting_is_off_by_default(world: World) -> None:
    """The setting starts as ``off``."""
    assert world.gate.settings.value("browser.session_relay") == "off"


def test_turning_relay_on_without_step_up_is_refused(world: World) -> None:
    """A change to ``on`` without a step-up is refused and the value stays ``off``."""
    gate = world.gate
    with pytest.raises(GateError, match="step-up"):
        gate.change_setting("browser.session_relay", "on", BRAIN)
    assert gate.settings.value("browser.session_relay") == "off"


def test_turning_relay_on_with_valid_step_up_is_accepted(world: World) -> None:
    """With a valid step-up the change to ``on`` is accepted."""
    gate = world.gate
    gate.change_setting("browser.session_relay", "on", world.brain())
    assert gate.settings.value("browser.session_relay") == "on"


def test_used_step_up_does_not_work_twice(world: World) -> None:
    """A used step-up does not work for a second loosening change."""
    gate = world.gate
    proof = world.proof()
    brain = Ask("control_center", "owner", proof)

    # First loosening: turn relay on
    gate.change_setting("browser.session_relay", "on", brain)
    assert gate.settings.value("browser.session_relay") == "on"

    # Turn it off (tightening, no proof needed)
    gate.change_setting("browser.session_relay", "off", BRAIN)
    assert gate.settings.value("browser.session_relay") == "off"

    # The same proof must not work for a second loosening
    with pytest.raises(GateError, match="step-up"):
        gate.change_setting("browser.session_relay", "on", brain)


def test_turning_relay_off_needs_no_step_up(world: World) -> None:
    """Turning the relay back to ``off`` is tightening, so no step-up needed."""
    gate = world.gate
    gate.change_setting("browser.session_relay", "on", world.brain())
    result = gate.change_setting("browser.session_relay", "off", BRAIN)
    assert result["direction"] == "tighten"
    assert gate.settings.value("browser.session_relay") == "off"


def test_relay_on_without_step_up_via_mock_routes(client: TestClient) -> None:
    """Through Brain's settings route on the mock backends.

    ``on`` without a step-up gets the same answer as the loosening switches
    already tested in tests/control_center/test_gate_routes.py (403 /
    step_up_required).
    """
    answer = client.put("/api/v1/settings/browser.session_relay", json={"value": "on"})
    assert answer.status_code == 403
    assert answer.json()["error"] == "step_up_required"


def test_relay_on_with_step_up_via_mock_routes(client: TestClient) -> None:
    """With a valid step-up the mock route accepts the change."""
    proof = _step_up(client)
    answer = client.put(
        "/api/v1/settings/browser.session_relay",
        json={"value": "on"},
        headers={"X-Step-Up": proof},
    )
    assert answer.status_code == 200
    assert answer.json()["value"] == "on"


def test_relay_off_denies_reading_a_listed_site(world: World) -> None:
    """With the setting ``off``, ``browser_relay.check`` denies reading a listed site."""
    sites = (Site(host="example.com", category="news"),)
    decision = check("read", "https://example.com/page", enabled=False, sites=sites)
    assert decision.verdict == Verdict.DENY
    assert "relay is off" in decision.reason


def _step_up(client: TestClient) -> str:
    """Run the mock passkey round and return a fresh proof."""
    challenge = client.post("/api/v1/step-up/challenge").json()["challenge"]
    answer = client.post(
        "/api/v1/step-up/verify",
        json={"challenge": challenge, "assertion": f"virtual:{challenge}"},
    )
    return answer.json()["proof"]
