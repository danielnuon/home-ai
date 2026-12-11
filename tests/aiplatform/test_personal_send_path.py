"""The mail.send connector: only the approved stored copy goes, once (Phase 16.2, 20.8, 25.2)."""

import hashlib
import inspect
import json
import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from aiplatform.approval_gate import outbound
from aiplatform.approval_gate.gate import GateError
from aiplatform.personal import send_path
from aiplatform.personal.send_path import (
    MockSender,
    Outbox,
    OutgoingMail,
    SendError,
    SendPath,
    action_for,
    draft_hash,
    mail_from_json,
)
from tests.aiplatform.gate_fixtures import BRAIN, World, build_world

ALLOWED = "pat@example.org"
CONTEXT = {
    "workspace": "personal",
    "data_class": "internal",
    "task_id": "task-1",
    "tier": "T2",
    "class": "R",
}
MAIL = OutgoingMail(
    account="icloud",
    principal="owner",
    to=(ALLOWED,),
    subject="Re: Thursday",
    body="Thursday at 6 works.",
)


class SeededOutbox(Outbox):
    """``get`` and ``finish`` as the queued tasks s1 and s2 must write them, for these tests."""

    def get(self, digest: str) -> tuple[OutgoingMail, str]:
        """The stored copy and its status."""
        row = self.conn.execute(
            "SELECT mail_json, status FROM outbox WHERE draft_sha256 = ?", (digest,)
        ).fetchone()
        if row is None:
            raise KeyError(digest)
        return mail_from_json(row["mail_json"]), row["status"]

    def finish(
        self, digest: str, status: str, *, approval_id: str, message_id: str | None, error: str
    ) -> None:
        """Record the end of a send."""
        cursor = self.conn.execute(
            "UPDATE outbox SET status = ?, message_id = ?, error = ?, done_at = ? "
            "WHERE draft_sha256 = ? AND status = 'sending' AND approval_id = ?",
            (status, message_id, error or None, self.clock(), digest, approval_id),
        )
        if cursor.rowcount != 1:
            raise SendError("not sending")


class GateRedeemer:
    """The gate as the tool server reaches it, redeeming for the ``aitools`` account."""

    def __init__(self, world: World) -> None:
        """Keep the world."""
        self.world = world

    def redeem(self, approval_id: str, token: str, action: dict[str, Any]) -> None:
        """Redeem through the gate."""
        self.world.gate.redeem(approval_id, token, action, "aitools")


class Setup:
    """A gate with mail sending on and Pat allowlisted, an outbox and a mock sender."""

    def __init__(self, tmp_path: Path) -> None:
        """Build everything."""
        self.world = build_world(tmp_path)
        self.world.enroll_first_passkey()
        self.world.gate.change_setting("outbound.mail_send", "on", self.world.brain())
        self.world.gate.allowlist.add(
            outbound.Entry(ALLOWED, "Pat", "home", "owner", frozenset({"reply"})), "ap_seed"
        )
        self.outbox = SeededOutbox(sqlite3.connect(":memory:", isolation_level=None), lambda: 5.0)
        self.sender = MockSender()
        self.path = SendPath(self.outbox, GateRedeemer(self.world), self.sender)

    def approve(self, mail: OutgoingMail = MAIL) -> tuple[str, str, dict[str, Any]]:
        """Keep ``mail``, request and approve its send; return id, token and action."""
        self.outbox.keep(mail)
        action = action_for(mail, "reply", CONTEXT)
        card = self.world.gate.request_approval(action, "aitools")
        token = self.world.gate.decide(card["id"], True, BRAIN)["token"]
        self.world.clock.now += 9  # past the undo hold
        return card["id"], token, action

    def status(self, mail: OutgoingMail = MAIL) -> str:
        """The stored copy's status."""
        return str(
            self.outbox.conn.execute(
                "SELECT status FROM outbox WHERE draft_sha256 = ?", (draft_hash(mail),)
            ).fetchone()[0]
        )


@pytest.fixture
def setup(tmp_path: Path) -> Iterator[Setup]:
    """A fresh setup."""
    yield Setup(tmp_path)


def test_an_approved_copy_is_sent_once(setup: Setup) -> None:
    """The stored copy goes to the sender and is recorded as sent; the token is then spent."""
    approval_id, token, action = setup.approve()
    assert setup.path.send(approval_id, token, action) == "mock-1"
    assert setup.sender.sent == [MAIL]
    assert setup.status() == "sent"
    with pytest.raises(SendError, match="already sent"):
        setup.path.send(approval_id, token, action)
    assert len(setup.sender.sent) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"to": ["other@example.org"]},
        {"to": []},
        {"cc": [ALLOWED]},
        {"bcc": ["hidden@example.org"]},
        {"subject": "Something else"},
        {"account": "gmail"},
    ],
)
def test_args_that_differ_from_the_copy_are_refused(setup: Setup, changes: dict[str, Any]) -> None:
    """Recipients, subject or account other than the stored copy's never reach the sender."""
    approval_id, token, action = setup.approve()
    changed = {**action, "args": {**action["args"], **changes}}
    with pytest.raises(SendError, match="differs"):
        setup.path.send(approval_id, token, changed)
    assert setup.sender.sent == []
    assert setup.path.send(approval_id, token, action) == "mock-1"


def test_a_tampered_copy_is_refused(setup: Setup) -> None:
    """A stored copy edited after approval no longer matches its hash and is not sent."""
    approval_id, token, action = setup.approve()
    stored = json.loads(
        setup.outbox.conn.execute("SELECT mail_json FROM outbox").fetchone()["mail_json"]
    )
    stored["bcc"] = ["spy@example.org"]
    setup.outbox.conn.execute("UPDATE outbox SET mail_json = ?", (json.dumps(stored),))
    with pytest.raises(SendError, match="no longer matches"):
        setup.path.send(approval_id, token, action)
    assert setup.sender.sent == []


def test_an_unknown_hash_and_other_tools_are_refused(setup: Setup) -> None:
    """Only a mail.send naming a kept copy is accepted."""
    approval_id, token, action = setup.approve()
    with pytest.raises(SendError, match="no stored copy"):
        setup.path.send(
            approval_id, token, {**action, "args": {**action["args"], "draft_sha256": "0" * 64}}
        )
    with pytest.raises(SendError, match=r"only an approved mail\.send"):
        setup.path.send(approval_id, token, {**action, "tool": "messages.send"})
    with pytest.raises(SendError, match=r"only an approved mail\.send"):
        setup.path.send(approval_id, token, {**action, "args": "x"})
    assert setup.sender.sent == []


def test_a_wrong_token_or_switched_off_sending_sends_nothing(setup: Setup) -> None:
    """The gate's refusal propagates and the copy stays kept."""
    approval_id, token, action = setup.approve()
    with pytest.raises(GateError):
        setup.path.send(approval_id, "not-the-token", action)
    setup.world.gate.change_setting("outbound.mail_send", "off", BRAIN)
    with pytest.raises(GateError, match="turned off"):
        setup.path.send(approval_id, token, action)
    assert setup.sender.sent == []
    assert setup.status() == "kept"


def test_a_failed_send_is_recorded_and_not_retried(setup: Setup) -> None:
    """A sender failure marks the copy failed; the spent token cannot try again."""
    approval_id, token, action = setup.approve()
    setup.sender.fail = True
    with pytest.raises(SendError, match="sending failed"):
        setup.path.send(approval_id, token, action)
    assert setup.status() == "failed"
    with pytest.raises(SendError, match="already failed"):
        setup.path.send(approval_id, token, action)
    assert setup.sender.sent == []


def test_two_approvals_of_one_draft_send_it_once(setup: Setup) -> None:
    """A second approval of the same copy spends its token but cannot send it again."""
    first = setup.approve()
    second_card = setup.world.gate.request_approval(first[2], "aitools")
    second_token = setup.world.gate.decide(second_card["id"], True, BRAIN)["token"]
    setup.world.clock.now += 9
    setup.path.send(*first)
    with pytest.raises(SendError):
        setup.path.send(second_card["id"], second_token, first[2])
    assert len(setup.sender.sent) == 1


def test_claim_refuses_a_copy_that_is_not_kept(setup: Setup) -> None:
    """Only one claim of a kept copy succeeds."""
    digest = setup.outbox.keep(MAIL)
    setup.outbox.claim(digest, "ap_1")
    with pytest.raises(SendError, match="no longer waiting"):
        setup.outbox.claim(digest, "ap_2")
    with pytest.raises(SendError):
        setup.outbox.claim("0" * 64, "ap_3")


def test_the_hash_covers_every_field() -> None:
    """Changing any field, the body and attachments included, changes the hash."""
    variants = [
        replace(MAIL, body="Friday instead."),
        replace(MAIL, attachments=(("a.pdf", "1" * 64),)),
        replace(MAIL, cc=(ALLOWED,)),
        replace(MAIL, bcc=(ALLOWED,)),
        replace(MAIL, to=(ALLOWED, "x@example.org")),
        replace(MAIL, subject="Re: Friday"),
        replace(MAIL, principal="mom"),
        replace(MAIL, account="gmail"),
    ]
    hashes = {draft_hash(mail) for mail in [MAIL, *variants]}
    assert len(hashes) == len(variants) + 1


def test_keep_is_idempotent_and_round_trips(setup: Setup) -> None:
    """Keeping a copy twice stores it once, and the stored JSON reads back equal."""
    mail = replace(MAIL, body="Ünïcode ✓", attachments=(("a.pdf", "1" * 64),))
    digest = setup.outbox.keep(mail)
    assert setup.outbox.keep(mail) == digest
    rows = setup.outbox.conn.execute("SELECT mail_json FROM outbox").fetchall()
    assert len(rows) == 1
    assert mail_from_json(rows[0]["mail_json"]) == mail
    assert draft_hash(mail_from_json(rows[0]["mail_json"])) == digest


SOURCE_PINS = {
    "SendPath.send": "05487663e29cb30a",
    "Outbox.__init__": "0d65a201381cd3e3",
    "Outbox.keep": "15675c791e3060fd",
    "Outbox.claim": "98755dbda0316efb",
    "draft_hash": "d54a2e24942510bb",
    "action_for": "909c751a949b095b",
    "mail_from_json": "27cbd89ee0c62c2b",
    "OutgoingMail": "a5f93083e4a4efe0",
}
"""sha256 prefix of the source Claude wrote; queue tasks s1 and s2 write get/finish bodies only."""

DOC_PINS = {"Outbox.get": "90a6f875ad072245", "Outbox.finish": "5a00234f88daaec0"}


def _named(name: str) -> object:
    """The object ``name`` (dotted) in ``send_path``."""
    obj: object = send_path
    for part in name.split("."):
        obj = getattr(obj, part)
    return obj


def _prefix(text: str) -> str:
    """A 16-character sha256 prefix."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


@pytest.mark.parametrize("name", sorted(SOURCE_PINS))
def test_the_checked_code_is_unchanged(name: str) -> None:
    """The security checks are Claude's; a queue task that edits them fails here."""
    assert _prefix(inspect.getsource(_named(name))) == SOURCE_PINS[name]  # type: ignore[arg-type]


@pytest.mark.parametrize("name", sorted(DOC_PINS))
def test_the_stub_contracts_are_unchanged(name: str) -> None:
    """The docstrings the queue tasks implement against are Claude's."""
    assert _prefix(inspect.getdoc(_named(name)) or "") == DOC_PINS[name]


def test_the_schema_is_unchanged() -> None:
    """The outbox table, its statuses included, is Claude's."""
    assert _prefix(send_path.OUTBOX_SCHEMA) == "dcee9b1a06225054"
