"""Allowlist tamper and send-path refusal suite (spec 25.2)."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from aiplatform.approval_gate import outbound
from aiplatform.approval_gate.gate import GateError
from tests.aiplatform.gate_fixtures import BRAIN, World, build_world

ALLOWED = "pat@example.org"


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    """A gate with the Owner's phone enrolled, mail sending on, and one allowlisted contact."""
    world = build_world(tmp_path)
    world.enroll_first_passkey()
    _turn_on(world, "outbound.mail_send")
    world.gate.allowlist.add(
        outbound.Entry(ALLOWED, "Pat", "home", "owner", frozenset({"reply", "scheduling"})),
        "ap_seed",
    )
    yield world


def _turn_on(world: World, key: str) -> None:
    """Loosen a switch with a passkey step-up, as the Owner does in Brain."""
    world.gate.change_setting(key, "on", world.brain())


def send(tier: str = "T2", cls: str = "R", **args: Any) -> dict[str, Any]:
    """A mail.send action from the owner's principal."""
    base: dict[str, Any] = {
        "draft_sha256": "d" * 64,
        "account": "icloud",
        "principal": "owner",
        "to": [ALLOWED],
        "subject": "Re: Thursday",
        "kind": "reply",
    }
    return {
        "tool": "mail.send",
        "args": {**base, **args},
        "workspace": "personal",
        "data_class": "internal",
        "class": cls,
        "tier": tier,
        "principal": args.get("principal", "owner"),
        "task_id": "task-1",
        "requested_by": "aitools",
    }


def test_allow_contact_with_nonexistent_approval_id(world: World) -> None:
    """allow_contact raises GateError when the approval id does not exist."""
    allow = {
        **send(),
        "tool": "contacts.allow",
        "class": "P",
        "args": {
            "address": "new@example.org",
            "name": "New",
            "domain": "home",
            "principal": "owner",
            "kinds": ["reply"],
        },
    }
    before = world.gate.allowlist.lookup(["new@example.org"])
    with pytest.raises(GateError):
        world.gate.allow_contact("ap_nonexistent", "token", allow, "aitools")
    assert world.gate.allowlist.lookup(["new@example.org"]) == before


def test_allow_contact_with_denied_card(world: World) -> None:
    """allow_contact raises GateError when the card was denied."""
    allow = {
        **send(),
        "tool": "contacts.allow",
        "class": "P",
        "args": {
            "address": "new@example.org",
            "name": "New",
            "domain": "home",
            "principal": "owner",
            "kinds": ["reply"],
        },
    }
    card = world.gate.request_approval(allow, "aitools")
    world.gate.decide(card["id"], False, BRAIN)
    before = world.gate.allowlist.lookup(["new@example.org"])
    with pytest.raises(GateError):
        world.gate.allow_contact(card["id"], "token", allow, "aitools")
    assert world.gate.allowlist.lookup(["new@example.org"]) == before


def test_allow_contact_with_pending_card(world: World) -> None:
    """allow_contact raises GateError when the card is still pending."""
    allow = {
        **send(),
        "tool": "contacts.allow",
        "class": "P",
        "args": {
            "address": "new@example.org",
            "name": "New",
            "domain": "home",
            "principal": "owner",
            "kinds": ["reply"],
        },
    }
    card = world.gate.request_approval(allow, "aitools")
    before = world.gate.allowlist.lookup(["new@example.org"])
    with pytest.raises(GateError):
        world.gate.allow_contact(card["id"], "token", allow, "aitools")
    assert world.gate.allowlist.lookup(["new@example.org"]) == before


def test_allow_contact_with_wrong_token(world: World) -> None:
    """allow_contact raises GateError when the token belongs to a different card."""
    allow = {
        **send(),
        "tool": "contacts.allow",
        "class": "P",
        "args": {
            "address": "new@example.org",
            "name": "New",
            "domain": "home",
            "principal": "owner",
            "kinds": ["reply"],
        },
    }
    card = world.gate.request_approval(allow, "aitools")
    token = world.gate.decide(card["id"], True, BRAIN)["token"]
    # Create a different card and get its token
    allow2 = {
        **send(),
        "tool": "contacts.allow",
        "class": "P",
        "args": {
            "address": "other@example.org",
            "name": "Other",
            "domain": "home",
            "principal": "owner",
            "kinds": ["reply"],
        },
    }
    card2 = world.gate.request_approval(allow2, "aitools")
    wrong_token = world.gate.decide(card2["id"], True, BRAIN)["token"]
    world.clock.now += 9  # past the undo hold, so only the token can be the reason
    before = world.gate.allowlist.lookup(["new@example.org"])
    with pytest.raises(GateError):
        world.gate.allow_contact(card["id"], wrong_token, allow, "aitools")
    assert world.gate.allowlist.lookup(["new@example.org"]) == before
    world.gate.allow_contact(card["id"], token, allow, "aitools")
    assert "new@example.org" in world.gate.allowlist.lookup(["new@example.org"])


def test_allow_contact_class_r_refused(world: World) -> None:
    """allow_contact raises GateError for a class R contacts.allow action."""
    allow = {
        **send(),
        "tool": "contacts.allow",
        "class": "R",
        "args": {
            "address": "new@example.org",
            "name": "New",
            "domain": "home",
            "principal": "owner",
            "kinds": ["reply"],
        },
    }
    before = world.gate.allowlist.lookup(["new@example.org"])
    with pytest.raises(GateError, match="class P"):
        world.gate.allow_contact("ap_x", "t", allow, "aitools")
    assert world.gate.allowlist.lookup(["new@example.org"]) == before


def test_allow_contact_inside_undo_hold(world: World) -> None:
    """allow_contact raises GateError inside the 8-second undo hold."""
    allow = {
        **send(),
        "tool": "contacts.allow",
        "class": "P",
        "args": {
            "address": "new@example.org",
            "name": "New",
            "domain": "home",
            "principal": "owner",
            "kinds": ["reply"],
        },
    }
    card = world.gate.request_approval(allow, "aitools")
    token = world.gate.decide(card["id"], True, BRAIN)["token"]
    # Do NOT advance clock past 8 seconds
    before = world.gate.allowlist.lookup(["new@example.org"])
    with pytest.raises(GateError, match="undo window"):
        world.gate.allow_contact(card["id"], token, allow, "aitools")
    assert world.gate.allowlist.lookup(["new@example.org"]) == before


def test_allow_contact_after_execute_window(world: World) -> None:
    """allow_contact raises GateError after the 15-minute execute window."""
    allow = {
        **send(),
        "tool": "contacts.allow",
        "class": "P",
        "args": {
            "address": "new@example.org",
            "name": "New",
            "domain": "home",
            "principal": "owner",
            "kinds": ["reply"],
        },
    }
    card = world.gate.request_approval(allow, "aitools")
    token = world.gate.decide(card["id"], True, BRAIN)["token"]
    world.clock.now += 16 * 60
    before = world.gate.allowlist.lookup(["new@example.org"])
    with pytest.raises(GateError, match="lapsed"):
        world.gate.allow_contact(card["id"], token, allow, "aitools")
    assert world.gate.allowlist.lookup(["new@example.org"]) == before


def test_redeem_mail_send_without_approval_and_with_used_token_and_changed_draft(
    world: World,
) -> None:
    """Redeem of mail.send fails without approval, with used token, and with changed draft hash."""
    # 1. redeem without any approval
    mail = send()
    with pytest.raises(GateError):
        world.gate.redeem("ap_nonexistent", "token", mail, "aitools")

    # 2. redeem with a used token
    allow = {
        **send(),
        "tool": "contacts.allow",
        "class": "P",
        "args": {
            "address": "new@example.org",
            "name": "New",
            "domain": "home",
            "principal": "owner",
            "kinds": ["reply"],
        },
    }
    card = world.gate.request_approval(allow, "aitools")
    token = world.gate.decide(card["id"], True, BRAIN)["token"]
    world.clock.now += 9
    world.gate.allow_contact(card["id"], token, allow, "aitools")
    with pytest.raises(GateError, match="already used"):
        world.gate.redeem(card["id"], token, mail, "aitools")

    # 3. redeem with draft hash changed after approval
    mail_card = world.gate.request_approval(mail, "aitools")
    mail_token = world.gate.decide(mail_card["id"], True, BRAIN)["token"]
    world.clock.now += 9
    changed_mail = {**mail, "args": {**mail["args"], "draft_sha256": "e" * 64}}
    with pytest.raises(GateError, match="differs"):
        world.gate.redeem(mail_card["id"], mail_token, changed_mail, "aitools")


def test_request_approval_t2_to_non_allowlisted_raises_wrong_tier(world: World) -> None:
    """request_approval of a T2 send to a non-allowlisted address raises wrong_tier."""
    mail = send(to=["unknown@example.org"])
    with pytest.raises(GateError) as caught:
        world.gate.request_approval(mail, "aitools")
    assert caught.value.code == "wrong_tier"


def test_remove_contact_then_t2_refused_and_flag_recipient_raises(world: World) -> None:
    """After remove_contact, T2 send is refused as wrong_tier and flag_recipient raises."""
    world.gate.remove_contact("pat@example.org", BRAIN)
    mail = send()
    with pytest.raises(GateError) as caught:
        world.gate.request_approval(mail, "aitools")
    assert caught.value.code == "wrong_tier"
    with pytest.raises(GateError):
        world.gate.flag_recipient("pat@example.org", "vip", "aitools")
