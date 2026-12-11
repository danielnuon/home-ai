"""Token pickup and the pending rows Brain reads (decision 247; spec 11.3 steps 5 to 7)."""

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from aiplatform.approval_gate import outbound
from aiplatform.approval_gate.gate import GateError
from aiplatform.approval_gate.server import GateServer
from tests.aiplatform.gate_fixtures import BRAIN, World, build_world
from tests.aiplatform.test_approval_gate_followups import PAT, SAM, send

Op = Callable[..., dict[str, Any]]


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    """Mail sending on, Pat and Sam allowlisted for replies, and a passkey enrolled."""
    world = build_world(tmp_path)
    world.enroll_first_passkey()
    world.gate.change_setting("outbound.mail_send", "on", world.brain())
    for address, name in ((PAT, "Pat"), (SAM, "Sam")):
        world.gate.allowlist.add(
            outbound.Entry(address, name, "home", "owner", frozenset({"reply"})), "ap_seed"
        )
    yield world


def _server(world: World, account: str) -> Op:
    server = GateServer(world.gate, lambda _uid: account)
    return lambda op, **fields: server.handle(0, {"op": op, **fields})


def test_the_deciding_front_end_never_sees_the_token(world: World) -> None:
    """Brain and the desk get the status; only the requester collects the token, once."""
    card = world.gate.request_approval(send(), "aitools")
    portal, tools = _server(world, "aiportal"), _server(world, "aitools")
    decided = portal("decide", id=card["id"], approve=True)
    assert decided == {"ok": True, "result": {"id": card["id"], "status": "approved"}}
    token = tools("collect", id=card["id"])["result"]["token"]
    world.clock.now += 9
    world.gate.redeem(card["id"], token, send(), "aitools")
    assert tools("collect", id=card["id"])["ok"] is False


def test_only_the_requester_may_collect(world: World) -> None:
    """Another account, the portal and the desk are refused; the token stays for the requester."""
    card = world.gate.request_approval(send(), "aitools")
    world.gate.decide(card["id"], True, BRAIN)
    with pytest.raises(GateError) as refused:
        world.gate.collect(card["id"], "aiportal")
    assert refused.value.code == "not_found"
    for account in ("aiportal", "root"):
        assert _server(world, account)("collect", id=card["id"]) == {
            "ok": False,
            "error": "denied",
        }
    assert world.gate.collect(card["id"], "aitools")


def test_nothing_to_collect_before_approval_after_denial_or_undo(world: World) -> None:
    """Pending, denied and undone cards hand out nothing."""
    pending = world.gate.request_approval(send(), "aitools")
    with pytest.raises(GateError) as early:
        world.gate.collect(pending["id"], "aitools")
    assert early.value.code == "not_approved"
    world.gate.decide(pending["id"], False, BRAIN)
    with pytest.raises(GateError):
        world.gate.collect(pending["id"], "aitools")
    undone = world.gate.request_approval(send(SAM), "aitools")
    world.gate.decide(undone["id"], True, BRAIN)
    world.gate.undo(undone["id"], BRAIN)
    world.gate.decide(undone["id"], False, BRAIN)
    with pytest.raises(GateError):
        world.gate.collect(undone["id"], "aitools")


def test_an_undo_then_approve_hands_out_only_the_new_token(world: World) -> None:
    """The first decision's token is dropped by the undo; the new one is collected."""
    card = world.gate.request_approval(send(), "aitools")
    first = world.gate.decide(card["id"], True, BRAIN)["token"]
    world.gate.undo(card["id"], BRAIN)
    second = world.gate.decide(card["id"], True, BRAIN)["token"]
    assert world.gate.collect(card["id"], "aitools") == second != first


def test_a_lapsed_approval_hands_out_nothing(world: World) -> None:
    """After the execute window the token is gone."""
    card = world.gate.request_approval(send(), "aitools")
    world.gate.decide(card["id"], True, BRAIN)
    world.clock.now += 16 * 60
    with pytest.raises(GateError) as lapsed:
        world.gate.collect(card["id"], "aitools")
    assert lapsed.value.code == "not_approved"


def test_a_batch_decision_hides_tokens_and_each_item_is_collected(world: World) -> None:
    """decide_batch answers ids only; the ticked items are collected, the denied ones are not."""
    batch = world.gate.request_batch([send(), send(SAM)], "aitools")
    ids = [item["id"] for item in batch["items"]]
    result = _server(world, "aiportal")("decide_batch", id=batch["id"], approve=ids[:1])
    assert result["result"] == {"id": batch["id"], "approved": [ids[0]], "denied": [ids[1]]}
    assert world.gate.collect(ids[0], "aitools")
    with pytest.raises(GateError):
        world.gate.collect(ids[1], "aitools")


def test_pending_rows_carry_the_batch_and_no_token_hash(world: World) -> None:
    """Brain reads batch_id and held_until; token_hash never leaves the gate."""
    single = world.gate.request_approval(send(subject="Alone"), "aitools")
    batch = world.gate.request_batch([send(), send(SAM)], "aitools")
    rows = _server(world, "aiportal")("pending")["result"]
    by_id = {row["id"]: row for row in rows}
    assert by_id[single["id"]]["batch_id"] is None
    assert {by_id[item["id"]]["batch_id"] for item in batch["items"]} == {batch["id"]}
    assert all("token_hash" not in row and "held_until" in row for row in rows)
    assert world.gate.batch_ids() == {item["id"]: batch["id"] for item in batch["items"]}
