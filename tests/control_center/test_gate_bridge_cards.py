"""Brain's Approvals on the real gate's cards (decision 247): GateBridge over the gate's ops."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from aiplatform.approval_gate import outbound
from aiplatform.approval_gate.client import GateRefusedError
from aiplatform.approval_gate.gate import GateError
from aiplatform.approval_gate.server import GateServer
from control_center.backends.errors import ConflictError, NotFoundError, StepUpRequiredError
from control_center.backends.gate.bridge import GateBridge
from control_center.backends.mock.world import build_world as build_brain_world
from control_center.contract.gate import ApprovalDecision, BatchToggle, DraftEdit
from control_center.events import EventBus
from tests.aiplatform.gate_fixtures import World, build_world
from tests.aiplatform.test_approval_gate_followups import PAT, SAM, send

APPROVE, DENY = ApprovalDecision(decision="approve"), ApprovalDecision(decision="deny")


class PortalClient:
    """The gate's socket as Brain's account (aiportal) sees it, without a socket."""

    def __init__(self, gate_world: World) -> None:
        """Serve `gate_world`'s gate to the aiportal account."""
        self.server = GateServer(gate_world.gate, lambda _uid: "aiportal")
        self.calls: list[str] = []
        self.results: list[Any] = []

    def call(self, op: str, **fields: Any) -> Any:
        """One request, raising as `GateClient.call` does."""
        self.calls.append(op)
        answer = self.server.handle(0, {"op": op, **fields})
        if not answer.get("ok"):
            code = str(answer.get("error", "unknown"))
            raise GateRefusedError(code, str(answer.get("message", code)))
        self.results.append(answer.get("result"))
        return answer.get("result")


@pytest.fixture
def gate(tmp_path: Path) -> Iterator[World]:
    """Mail sending on, Pat and Sam allowlisted for replies, a passkey enrolled."""
    world = build_world(tmp_path)
    world.enroll_first_passkey()
    world.gate.change_setting("outbound.mail_send", "on", world.brain())
    for address, name in ((PAT, "Pat"), (SAM, "Sam")):
        world.gate.allowlist.add(
            outbound.Entry(address, name, "home", "owner", frozenset({"reply"})), "ap_seed"
        )
    yield world


@pytest.fixture
def bridge(gate: World) -> GateBridge:
    """Brain's gate backend on an empty (live) world, clocked with the gate."""
    clock = lambda: datetime.fromtimestamp(gate.clock.now, UTC)  # noqa: E731
    world = build_brain_world(EventBus(), clock, live=True)
    bridge = GateBridge(world, PortalClient(gate))  # type: ignore[arg-type]
    return bridge


def _client(bridge: GateBridge) -> PortalClient:
    """The fake socket behind a bridge."""
    client = bridge._client
    assert isinstance(client, PortalClient)
    return client


def test_pending_gate_cards_are_listed(gate: World, bridge: GateBridge) -> None:
    """A single card and a batch card, oldest first, from the gate's own rows."""
    single = gate.gate.request_approval(send(subject="Alone"), "aitools")
    batch = gate.gate.request_batch([send(), send(SAM)], "aitools")
    listed = bridge.list_approvals()
    assert [c.id for c in listed] == [single["id"], batch["id"]]
    assert listed[0].recipient == PAT and listed[0].tier == "T2" and not listed[0].needs_step_up
    assert [m.recipient for m in listed[1].batch or []] == [PAT, SAM]


def test_approving_a_card_approves_it_at_the_gate_and_never_holds_a_token(
    gate: World, bridge: GateBridge
) -> None:
    """The gate records the decision; Brain shows it with an undo window; the requester collects."""
    card = gate.gate.request_approval(send(), "aitools")
    done = bridge.decide(card["id"], APPROVE, None)
    assert done.state == "approved" and done.undo_until is not None
    assert gate.gate.approvals.get(card["id"])["status"] == "approved"
    assert not any("token" in str(result) for result in _client(bridge).results)
    assert gate.gate.collect(card["id"], "aitools")
    assert [c.id for c in bridge.list_approvals()] == [card["id"]]
    with pytest.raises(ConflictError):
        bridge.decide(card["id"], APPROVE, None)


def test_undo_returns_the_card_to_pending_at_the_gate(gate: World, bridge: GateBridge) -> None:
    """Inside the hold the gate undoes it; after it, the gate refuses."""
    card = gate.gate.request_approval(send(), "aitools")
    bridge.decide(card["id"], DENY, None)
    again = bridge.undo_decision(card["id"])
    assert again.state == "pending" and gate.gate.approvals.get(card["id"])["status"] == "pending"
    bridge.decide(card["id"], APPROVE, None)
    gate.clock.now += 9
    with pytest.raises(ConflictError):
        bridge.undo_decision(card["id"])
    with pytest.raises(ConflictError):
        bridge.undo_decision("ap_never")


def test_a_batch_sends_only_the_ticked_messages(gate: World, bridge: GateBridge) -> None:
    """Unticking stays in Brain until approval; the gate then approves only the ticked."""
    batch = gate.gate.request_batch([send(), send(SAM)], "aitools")
    first, second = (item["id"] for item in batch["items"])
    card = bridge.toggle_batch_message(batch["id"], second, BatchToggle(included=False))
    assert [m.included for m in card.batch or []] == [True, False]
    assert gate.gate.approvals.get(second)["status"] == "pending"
    with pytest.raises(ConflictError):
        bridge.toggle_batch_message(batch["id"], first, BatchToggle(included=False))
    with pytest.raises(NotFoundError):
        bridge.toggle_batch_message(batch["id"], "ap_other", BatchToggle(included=False))
    done = bridge.decide(batch["id"], APPROVE, None)
    assert done.decided_note == "Approved · sending 1 of 2"
    assert gate.gate.approvals.get(first)["status"] == "approved"
    assert gate.gate.approvals.get(second)["status"] == "denied"


def test_retick_and_deny_a_batch_then_undo_it(gate: World, bridge: GateBridge) -> None:
    """Ticking again restores a message; denying denies every item; undo restores them all."""
    batch = gate.gate.request_batch([send(), send(SAM)], "aitools")
    ids = [item["id"] for item in batch["items"]]
    bridge.toggle_batch_message(batch["id"], ids[1], BatchToggle(included=False))
    card = bridge.toggle_batch_message(batch["id"], ids[1], BatchToggle(included=True))
    assert all(m.included for m in card.batch or [])
    bridge.decide(batch["id"], DENY, None)
    assert {gate.gate.approvals.get(i)["status"] for i in ids} == {"denied"}
    again = bridge.undo_decision(batch["id"])
    assert again.id == batch["id"] and again.state == "pending"
    assert {gate.gate.approvals.get(i)["status"] for i in ids} == {"pending"}


def test_a_class_c_card_needs_the_passkey_at_the_gate(gate: World, bridge: GateBridge) -> None:
    """Without a proof the gate refuses and Brain asks for the passkey; with one it approves."""
    action = {
        "tool": "repo.push",
        "args": {"branch": "main"},
        "workspace": "dev",
        "data_class": "internal",
        "class": "C",
        "principal": "owner",
        "task_id": "task-9",
    }
    card = gate.gate.request_approval(action, "aitools")
    listed = bridge.list_approvals()[0]
    assert listed.needs_step_up
    with pytest.raises(StepUpRequiredError):
        bridge.decide(card["id"], APPROVE, None)
    assert bridge.decide(card["id"], APPROVE, gate.proof()).state == "approved"


def test_gate_cards_cannot_be_reworded_or_allowlisted_here(gate: World, bridge: GateBridge) -> None:
    """The message is fixed by its hash; allowlisting from the card is not wired yet."""
    card = gate.gate.request_approval(send(), "aitools")
    with pytest.raises(ConflictError):
        bridge.edit_draft(card["id"], DraftEdit(draft="Other words"))
    with pytest.raises(ConflictError):
        bridge.allow_recipient(card["id"], None)


def test_an_expired_card_is_gone_and_cannot_be_decided(gate: World, bridge: GateBridge) -> None:
    """Past its expiry the gate drops it; deciding it says so."""
    card = gate.gate.request_approval(send(), "aitools")
    gate.clock.now += 3 * 3600
    assert bridge.list_approvals() == []
    with pytest.raises(ConflictError):
        bridge.decide(card["id"], APPROVE, None)
    with pytest.raises(GateError):
        gate.gate.collect(card["id"], "aitools")
