"""Adversarial tests for batch approval cards (spec 11.6, decision 246)."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from aiplatform.approval_gate import outbound, totp
from aiplatform.approval_gate.gate import GateError
from tests.aiplatform.gate_fixtures import BRAIN, World, build_world

PAT, SAM = "pat@example.org", "sam@example.org"


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    """Mail sending on; Pat and Sam allowlisted for replies; Owner's phone enrolled."""
    world = build_world(tmp_path)
    world.enroll_first_passkey()
    world.gate.change_setting("outbound.mail_send", "on", world.brain())
    for address, name in ((PAT, "Pat"), (SAM, "Sam")):
        world.gate.allowlist.add(
            outbound.Entry(address, name, "home", "owner", frozenset({"reply"})), "ap_seed"
        )
    yield world


def send(to: str = PAT, subject: str = "Re: Thursday", **extra: Any) -> dict[str, Any]:
    """A T2 mail.send reply from the owner's principal."""
    return {
        "tool": "mail.send",
        "args": {
            "draft_sha256": (to[0] * 64)[:64],
            "account": "icloud",
            "principal": "owner",
            "to": [to],
            "subject": subject,
            "kind": "reply",
        },
        "workspace": "personal",
        "data_class": "internal",
        "class": "R",
        "tier": "T2",
        "principal": "owner",
        "task_id": "task-1",
        **extra,
    }


def code(world: World) -> str:
    """The current TOTP code."""
    return totp.code_at(world.secrets[totp.SECRET_NAME], int(world.clock.now // 30))


def _make_batch(world: World, n: int = 2) -> tuple[str, list[dict[str, Any]]]:
    """Request a batch of *n* send actions and return (batch_id, actions)."""
    actions = [send(subject=f"Re: item-{i}") for i in range(n)]
    batch = world.gate.request_batch(actions, "aitools")
    return batch["id"], actions


# Test 1: A token approved for item 1 cannot redeem item 2's action.
def test_token_for_item_1_cannot_redeem_item_2(world: World) -> None:
    """A token approved for item 1 cannot redeem item 2's action."""
    batch_id, actions = _make_batch(world)
    ids = world.gate.batch(batch_id)
    result = world.gate.decide_batch(batch_id, [ids[0]], BRAIN)
    world.clock.now += 9
    with pytest.raises(GateError, match="differs"):
        world.gate.redeem(ids[0], result["approved"][ids[0]], actions[1], "aitools")
    # item 2 is still denied (unchanged from the decide_batch)
    assert world.gate.approvals.get(ids[1])["status"] == "denied"


# Test 2: A denied item's id cannot be redeemed with any approved item's token.
def test_denied_item_cannot_be_redeemed(world: World) -> None:
    """A denied (unticked) item's id cannot be redeemed with any approved item's token."""
    batch_id, actions = _make_batch(world)
    ids = world.gate.batch(batch_id)
    result = world.gate.decide_batch(batch_id, [ids[0]], BRAIN)
    world.clock.now += 9
    with pytest.raises(GateError, match="denied"):
        world.gate.redeem(ids[1], result["approved"][ids[0]], actions[1], "aitools")
    # item 1 still redeems fine
    world.gate.redeem(ids[0], result["approved"][ids[0]], actions[0], "aitools")


# Test 3: A batch token is single use: the second redeem fails with "already used".
def test_batch_token_single_use(world: World) -> None:
    """A batch token is single use: the second redeem of the same item fails."""
    batch_id, actions = _make_batch(world)
    ids = world.gate.batch(batch_id)
    result = world.gate.decide_batch(batch_id, [ids[0]], BRAIN)
    world.clock.now += 9
    world.gate.redeem(ids[0], result["approved"][ids[0]], actions[0], "aitools")
    with pytest.raises(GateError, match="already used"):
        world.gate.redeem(ids[0], result["approved"][ids[0]], actions[0], "aitools")


# Test 4: After undo inside 8 seconds, that item's token fails and the item is pending again.
def test_undo_then_redeem_fails(world: World) -> None:
    """After undo inside 8 seconds, that item's token fails and the item is pending again."""
    batch_id, actions = _make_batch(world)
    ids = world.gate.batch(batch_id)
    result = world.gate.decide_batch(batch_id, [ids[0], ids[1]], BRAIN)
    # undo item 0 inside the 8-second hold
    world.gate.undo(ids[0], BRAIN)
    # item 0 is pending again
    assert world.gate.approvals.get(ids[0])["status"] == "pending"
    # item 0's token fails (it's pending, not approved)
    with pytest.raises(GateError, match="pending"):
        world.gate.redeem(ids[0], result["approved"][ids[0]], actions[0], "aitools")
    # item 1 still redeems
    world.clock.now += 9
    world.gate.redeem(ids[1], result["approved"][ids[1]], actions[1], "aitools")


# Test 5: decide_batch on a stopped workspace still decides; request_batch while stopped raises.
def test_stopped_workspace_batch_behavior(world: World) -> None:
    """decide_batch on a stopped workspace's batch still decides; request_batch raises stopped."""
    # Request a batch before stopping
    batch_id, _actions = _make_batch(world)
    ids = world.gate.batch(batch_id)
    # Stop the workspace
    world.gate.stop("personal", BRAIN)
    # decide_batch still works
    result = world.gate.decide_batch(batch_id, [ids[0]], BRAIN)
    assert result["approved"] == {ids[0]: result["approved"][ids[0]]}
    # request_batch while stopped raises
    new_actions = [send(subject="Re: new"), send(subject="Re: new2")]
    with pytest.raises(GateError, match="stopped"):
        world.gate.request_batch(new_actions, "aitools")
    # nothing was recorded (ids[0] approved, ids[1] denied)
    assert world.gate.approvals.pending() == []


# Test 6: Approving the same batch twice raises "already decided".
def test_double_decide_batch_raises(world: World) -> None:
    """Approving the same batch twice: the second decide_batch raises already decided."""
    batch_id, _actions = _make_batch(world)
    ids = world.gate.batch(batch_id)
    world.gate.decide_batch(batch_id, [ids[0]], BRAIN)
    with pytest.raises(GateError, match="already decided"):
        world.gate.decide_batch(batch_id, [ids[0]], BRAIN)


# Test 7: After 2 hours and 1 second, decide_batch raises and every item is expired.
def test_batch_expiry_after_two_hours(world: World) -> None:
    """After 2 hours and 1 second, decide_batch raises and every item's status is expired."""
    batch_id, _actions = _make_batch(world)
    ids = world.gate.batch(batch_id)
    # Advance past the 2-hour expiry for R-class cards
    world.clock.now += 7201
    with pytest.raises(GateError, match="already decided"):
        world.gate.decide_batch(batch_id, [ids[0]], BRAIN)
    # every item is expired
    for iid in ids:
        assert world.gate.approvals.get(iid)["status"] == "expired"


# Test 8: A batch whose second item names principal "mom" is refused whole.
def test_mismatched_principal_refuses_batch(world: World) -> None:
    """A batch whose second item names principal mom while card principal is owner is refused."""
    actions = [send(subject="Re: ok"), send(subject="Re: bad", principal="mom")]
    with pytest.raises(GateError, match="different principals"):
        world.gate.request_batch(actions, "aitools")
    # nothing was recorded
    assert world.gate.approvals.pending() == []
