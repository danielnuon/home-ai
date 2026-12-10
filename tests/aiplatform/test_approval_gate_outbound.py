"""The send path in the gate: tiers from recipients, the allowlist, switches (11.6, 20.8, 25.2)."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from aiplatform.approval_gate import outbound
from aiplatform.approval_gate.gate import Ask, GateError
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


def test_t2_to_an_allowlisted_contact_is_class_r(world: World) -> None:
    """An allowlisted reply is T2: one tap in Brain."""
    card = world.gate.request_approval(send(), "aitools")
    assert world.gate.decide(card["id"], True, BRAIN)["status"] == "approved"


@pytest.mark.parametrize(
    "changes",
    [
        {"to": ["new@example.org"]},
        {"cc": ["new@example.org"]},
        {"bcc": ["new@example.org"]},
        {"kind": "notice"},
        {"kind": "outreach"},
        {"kind": "quote_request"},
        {"principal": "mom"},
        {"to": [ALLOWED, "x@example.org"]},
    ],
)
def test_the_gate_raises_a_send_to_t3(world: World, changes: dict[str, Any]) -> None:
    """A new recipient, a never-allowlisted kind, an uncovered kind or another principal is T3."""
    with pytest.raises(GateError, match="T3"):
        world.gate.request_approval(send(**changes), "aitools")
    card = world.gate.request_approval(send("T3", "C", **changes), "aitools")
    with pytest.raises(GateError, match="step"):
        world.gate.decide(card["id"], True, BRAIN)


def test_a_flagged_tenant_is_always_t3(world: World) -> None:
    """Flagging an allowlisted address as a tenant makes every message to it T3."""
    world.gate.allowlist._db.execute(
        "INSERT INTO recipient_flags (address, flag, added) VALUES (?, 'tenant', 0)", (ALLOWED,)
    )
    with pytest.raises(GateError, match="registered tenant"):
        world.gate.request_approval(send(), "aitools")


@pytest.mark.parametrize(
    "to",
    [
        ["Pat <pat@example.org>"],
        ["pat@exаmple.org"],
        ["pat@[127.0.0.1]"],
        ["pat@example"],
        ["PAT@example.org"],
        ["pat@example.org\n"],
        ["pat@example.org\nBcc: x@evil.test"],
        ["+1 415 555 0100"],
        [],
        "pat@example.org",
        [["pat@example.org"]],
    ],
)
def test_unusable_recipients_are_refused(world: World, to: Any) -> None:
    """Display names, look-alike characters, IP literals, empty and non-list recipients fail."""
    with pytest.raises(GateError) as caught:
        world.gate.request_approval(send(to=to), "aitools")
    assert caught.value.code == "bad_send"


def test_the_card_principal_must_match_the_args(world: World) -> None:
    """A card cannot show one principal while the send is for another."""
    action = send()
    action["principal"] = "mom"
    with pytest.raises(GateError, match="different principals"):
        world.gate.request_approval(action, "aitools")


def test_sending_off_refuses_request_and_redeem(world: World) -> None:
    """With the switch off nothing is requested, and an approved send cannot run (25.2)."""
    card = world.gate.request_approval(send(), "aitools")
    token = world.gate.decide(card["id"], True, BRAIN)["token"]
    world.clock.now += 9
    world.gate.change_setting("outbound.mail_send", "off", BRAIN)
    with pytest.raises(GateError, match="turned off"):
        world.gate.redeem(card["id"], token, send(), "aitools")
    with pytest.raises(GateError, match="turned off"):
        world.gate.request_approval(send(), "aitools")
    invite = {**send(), "tool": "calendar.invite", "args": {"attendees": [ALLOWED]}}
    assert outbound.recipients("calendar.invite", invite["args"]) == (ALLOWED,)
    with pytest.raises(GateError, match="turned off"):
        world.gate.request_approval(invite, "aitools")


def test_discord_needs_a_code_even_for_t2(world: World) -> None:
    """Decision 102: a T2 send approved in Discord needs a TOTP code."""
    card = world.gate.request_approval(send(), "aitools")
    with pytest.raises(GateError, match="code"):
        world.gate.decide(card["id"], True, Ask("discord", "owner"))


def test_only_an_approved_card_adds_a_contact(world: World) -> None:
    """contacts.allow adds an entry only by redeeming its approved class P card, once."""
    args = {
        "address": "new@example.org",
        "name": "New",
        "domain": "home",
        "principal": "owner",
        "kinds": ["reply"],
    }
    allow = {**send(), "tool": "contacts.allow", "class": "P", "args": args}
    allow.pop("tier")
    card = world.gate.request_approval(allow, "aitools")
    with pytest.raises(GateError):
        world.gate.allow_contact(card["id"], "forged", allow, "aitools")
    token = world.gate.decide(card["id"], True, BRAIN)["token"]
    world.clock.now += 9
    changed = {**allow, "args": {**args, "kinds": ["reply", "scheduling"]}}
    with pytest.raises(GateError, match="differs"):
        world.gate.allow_contact(card["id"], token, changed, "aitools")
    world.gate.allow_contact(card["id"], token, allow, "aitools")
    assert "new@example.org" in world.gate.allowlist.lookup(["new@example.org"])
    with pytest.raises(GateError, match="already used"):
        world.gate.allow_contact(card["id"], token, allow, "aitools")


@pytest.mark.parametrize(
    "changes",
    [
        {"kinds": ["outreach"]},
        {"kinds": ["notice"]},
        {"kinds": []},
        {"address": "New@Example.org"},
        {"principal": " "},
    ],
)
def test_bad_allowlist_entries_are_refused(world: World, changes: dict[str, Any]) -> None:
    """Outreach and notices are never allowlisted; addresses must be normalized."""
    args = {
        "address": "new@example.org",
        "name": "New",
        "domain": "home",
        "principal": "owner",
        "kinds": ["reply"],
    }
    allow = {**send(), "tool": "contacts.allow", "class": "P", "args": {**args, **changes}}
    with pytest.raises(GateError):
        world.gate.allow_contact("ap_x", "t", allow, "aitools")


def test_a_class_r_allow_card_is_refused(world: World) -> None:
    """An allowlist addition needs class P, not a runtime card."""
    allow = {**send(), "tool": "contacts.allow", "class": "R"}
    with pytest.raises(GateError, match="class P"):
        world.gate.allow_contact("ap_x", "t", allow, "aitools")


def test_normalize() -> None:
    """Emails are lower-cased ASCII; phones become E.164; everything else is refused."""
    assert outbound.normalize(" Pat@Example.ORG ") == "pat@example.org"
    assert outbound.normalize("+1 (415) 555-0100") == "+14155550100"
    for bad in (
        "4155550100",
        "pat@example.org\nBcc: x@evil.test",
        "a@b.c",
        "a@b.com;c@d.com",
        7,
        None,
    ):
        assert outbound.normalize(bad) is None


def test_unknown_send_arguments_are_refused(world: World) -> None:
    """A recipient cannot hide in an argument the gate does not read."""
    with pytest.raises(GateError, match="cannot carry"):
        world.gate.request_approval(send(reply_to=["x@evil.test"]), "aitools")
