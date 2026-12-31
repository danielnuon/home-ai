"""Prove an allowlisted reply can still require its own fresh passkey."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from aiplatform.approval_gate import outbound
from aiplatform.approval_gate.gate import GateError
from aiplatform.personal import send_path
from tests.aiplatform.gate_fixtures import BRAIN, World, build_world

ALLOWED = "pat@example.org"


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    """A gate with the Owner's phone enrolled, mail sending on, and one allowlisted contact."""
    world = build_world(tmp_path)
    world.enroll_first_passkey()
    _turn_on(world, "outbound.mail_send")
    world.gate.allowlist.add(
        outbound.Entry(ALLOWED, "Pat", "home", "owner", frozenset({"reply"})),
        "ap_seed",
    )
    yield world


def _turn_on(world: World, key: str) -> None:
    """Loosen a switch with a passkey step-up, as the Owner does in Brain."""
    world.gate.change_setting(key, "on", world.brain())


def _make_mail(body: str) -> send_path.OutgoingMail:
    """A synthetic OutgoingMail to the allowlisted recipient."""
    return send_path.OutgoingMail(
        account="icloud",
        principal="owner",
        to=("pat@example.org",),
        subject="Re: Thursday",
        body=body,
    )


def _action_for(mail: send_path.OutgoingMail, task_id: str) -> dict:
    """An action requesting T3/C for the mail with the given task_id."""
    return send_path.action_for(
        mail,
        kind="reply",
        context={
            "workspace": "personal",
            "data_class": "internal",
            "task_id": task_id,
            "tier": "T3",
            "class": "C",
        },
    )


def test_two_drafts_with_different_bodies_have_different_digests(world: World) -> None:
    """Two OutgoingMail with different bodies produce different draft digests."""
    mail_a = _make_mail("Hello world.")
    mail_b = _make_mail("Goodbye world.")
    digest_a = send_path.draft_hash(mail_a)
    digest_b = send_path.draft_hash(mail_b)
    assert digest_a != digest_b


def test_class_c_refuses_plain_brain(world: World) -> None:
    """Without a proof, class C refuses approval from plain BRAIN even for the allowlisted recipient."""
    mail = _make_mail("Hello world.")
    action = _action_for(mail, "task-1")
    card = world.gate.request_approval(action, "aitools")
    with pytest.raises(GateError, match="This needs a step-up"):
        world.gate.decide(card["id"], True, BRAIN)


def test_each_t3_c_card_needs_its_own_fresh_passkey(world: World) -> None:
    """Two T3/C cards: the first brain() approves one, the same Ask fails the other, a new brain() succeeds."""
    mail_a = _make_mail("Hello world.")
    mail_b = _make_mail("Goodbye world.")

    assert send_path.draft_hash(mail_a) != send_path.draft_hash(mail_b)

    action_a = _action_for(mail_a, "task-1")
    action_b = _action_for(mail_b, "task-2")

    card_a = world.gate.request_approval(action_a, "aitools")
    card_b = world.gate.request_approval(action_b, "aitools")

    assert card_a["id"] != card_b["id"]

    ask = world.brain()

    result_a = world.gate.decide(card_a["id"], True, ask)
    assert result_a["status"] == "approved"

    with pytest.raises(GateError, match="expired or was already used"):
        world.gate.decide(card_b["id"], True, ask)

    ask2 = world.brain()
    result_b = world.gate.decide(card_b["id"], True, ask2)
    assert result_b["status"] == "approved"
