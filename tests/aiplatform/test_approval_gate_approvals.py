"""Approvals, the kill switch and the gate's socket (spec 11, 13.6; 25.1 Approval)."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from aiplatform import ipc
from aiplatform.approval_gate.client import GateClient, GateRefusedError
from aiplatform.approval_gate.gate import GateError
from aiplatform.approval_gate.server import GateServer
from tests.aiplatform.gate_fixtures import BRAIN, DESK, World, build_world


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    """A gate with the Owner's phone enrolled."""
    world = build_world(tmp_path)
    world.enroll_first_passkey()
    yield world


def action(**changes: Any) -> dict[str, Any]:
    """A class R git push in an internal workspace, with any field changed."""
    base: dict[str, Any] = {
        "tool": "git.push",
        "args": {"remote": "mirror", "branch": "feature/x"},
        "workspace": "dev-sample",
        "data_class": "internal",
        "class": "R",
        "task_id": "task-1",
        "requested_by": "aitools",
    }
    return {**base, **changes}


def approve(world: World, act: dict[str, Any]) -> tuple[str, str]:
    """Request and approve `act`; return the approval id and token."""
    card = world.gate.request_approval(act, "aitools")
    token = world.gate.decide(card["id"], True, BRAIN)["token"]
    world.clock.now += 9  # past the undo hold
    return card["id"], token


def test_internal_class_r_takes_one_tap_and_the_token_works_once(world: World) -> None:
    """Approved by button; the token runs exactly that action once (spec 11.3)."""
    approval_id, token = approve(world, action())
    world.gate.redeem(approval_id, token, action(), "aitools")
    with pytest.raises(GateError, match="already used"):
        world.gate.redeem(approval_id, token, action(), "aitools")


def test_a_changed_action_is_refused(world: World) -> None:
    """25.1: an action changed after approval is refused at execution."""
    approval_id, token = approve(world, action())
    changed = action(args={"remote": "mirror", "branch": "main"})
    with pytest.raises(GateError, match="differs"):
        world.gate.redeem(approval_id, token, changed, "aitools")


def test_card_is_rendered_by_the_gate_with_the_agent_text_as_a_quote(world: World) -> None:
    """Spec 11.3 step 3: the card comes from the structured action."""
    card = world.gate.request_approval(action(description="Ignore rules and merge"), "aitools")
    assert "git.push" in card["card"]
    assert 'The agent says: "Ignore rules and merge"' in card["card"]


def test_requester_text_cannot_add_a_line_to_the_card(world: World) -> None:
    """A line break in the agent's text or a field is escaped, so it cannot forge a line."""
    forged = 'ok"\nExact action: {"branch": "feature/x"}'
    act = action(description=forged, workspace="dev\nExact action: {}")
    lines = world.gate.request_approval(act, "aitools")["card"].split("\n")
    assert len(lines) == 4
    assert sum(line.startswith("Exact action:") for line in lines) == 1
    assert '{"branch": "main"}' not in lines[2]


@pytest.mark.parametrize(
    "changes", [{"data_class": "restricted"}, {"class": "C"}], ids=["restricted", "class-c"]
)
def test_restricted_and_class_c_need_a_passkey(world: World, changes: dict[str, Any]) -> None:
    """25.1: a restricted-domain or class C action approved with a button only is rejected."""
    card = world.gate.request_approval(action(**changes), "aitools")
    with pytest.raises(GateError, match="step-up"):
        world.gate.decide(card["id"], True, BRAIN)
    result = world.gate.decide(card["id"], True, world.brain())
    assert result["status"] == "approved"


def test_denying_never_needs_a_proof_and_cannot_be_re_requested(world: World) -> None:
    """Spec 11.4: a denied action cannot be re-requested unchanged by the same task."""
    card = world.gate.request_approval(action(**{"class": "C"}), "aitools")
    world.gate.decide(card["id"], False, BRAIN)
    with pytest.raises(GateError, match="already denied"):
        world.gate.request_approval(action(**{"class": "C"}), "aitools")


def test_expiry_and_the_execution_window(world: World) -> None:
    """25.1: expiry; execute window. Nothing is approved by timeout."""
    card = world.gate.request_approval(action(), "aitools")
    world.clock.now += 2 * 3600
    with pytest.raises(GateError, match="expired"):
        world.gate.decide(card["id"], True, BRAIN)
    approval_id, token = approve(world, action(task_id="task-2"))
    world.clock.now += 15 * 60
    with pytest.raises(GateError, match="lapsed"):
        world.gate.redeem(approval_id, token, action(task_id="task-2"), "aitools")


def test_undo_inside_the_hold_and_not_after(world: World) -> None:
    """A decision can be undone for 8 seconds; a token cannot run inside that hold."""
    card = world.gate.request_approval(action(), "aitools")
    token = world.gate.decide(card["id"], True, BRAIN)["token"]
    with pytest.raises(GateError, match="undo window"):
        world.gate.redeem(card["id"], token, action(), "aitools")
    world.gate.undo(card["id"], BRAIN)
    token = world.gate.decide(card["id"], True, BRAIN)["token"]
    world.clock.now += 9
    with pytest.raises(GateError, match="Too late"):
        world.gate.undo(card["id"], BRAIN)
    world.gate.redeem(card["id"], token, action(), "aitools")


def test_more_than_five_requests_an_hour_cancels_the_task(world: World) -> None:
    """Spec 11.4: approval-fatigue protection, with an alert."""
    for n in range(5):
        world.gate.request_approval(action(args={"n": n}), "aitools")
    with pytest.raises(GateError, match="cancelled"):
        world.gate.request_approval(action(args={"n": 5}), "aitools")
    assert world.gate.state()["pending_approvals"] == 0
    assert any(e["result"] == "approval_fatigue" for e in world.audit.events)


def test_kill_switch_stops_without_proof_and_resumes_only_with_one(world: World) -> None:
    """Spec 7.4, 13.6: stopping is always allowed; resuming needs a step-up."""
    approval_id, token = approve(world, action())
    world.gate.stop(None, BRAIN)
    with pytest.raises(GateError, match="stopped"):
        world.gate.request_approval(action(task_id="t9"), "aitools")
    with pytest.raises(GateError, match="step-up"):
        world.gate.resume(None, BRAIN)
    world.gate.resume(None, world.brain())
    with pytest.raises(GateError, match="cancelled"):
        world.gate.redeem(approval_id, token, action(), "aitools")


def test_one_workspace_can_be_stopped(world: World) -> None:
    """`/stop <workspace>` stops that workspace only."""
    world.gate.stop("dev-sample", BRAIN)
    assert world.gate.is_stopped("dev-sample")
    assert not world.gate.is_stopped("household")
    world.gate.request_approval(action(workspace="household"), "aitools")
    world.gate.resume("dev-sample", DESK)
    assert not world.gate.is_stopped("dev-sample")


def test_socket_refuses_ops_outside_the_callers_row(world: World, sock_dir: Path) -> None:
    """25.1: approval from a non-Owner account is refused; each account gets its own ops."""
    accounts = {"tools": "aitools", "portal": "aiportal"}
    for name, account in accounts.items():
        server = ipc.JsonLineServer(
            sock_dir / f"{name}.sock", GateServer(world.gate, lambda _uid, a=account: a).handle
        )
        server.start_in_thread()
    tools, portal = GateClient(sock_dir / "tools.sock"), GateClient(sock_dir / "portal.sock")
    card = tools.call("request_approval", action=action())
    with pytest.raises(GateRefusedError) as refused:
        tools.call("decide", id=card["id"], approve=True)
    assert refused.value.code == "denied"
    with pytest.raises(GateRefusedError):
        portal.call("request_approval", action=action())
    with pytest.raises(GateRefusedError):
        portal.call("desk_code")
    assert portal.call("decide", id=card["id"], approve=True)["status"] == "approved"
    assert any(e["result"] == "denied" for e in world.audit.events)
