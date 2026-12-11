"""``calendar.invite`` and ``messages.send`` send path (decision 248; spec 20.8, Phase 16.4).

Until queue tasks ci1, tx1, st1 and st2 land, ``seeded`` stands in for the four stub bodies so
the order of checks Claude wrote can be tested now; the review of st2 removes it.
"""

import hashlib
import inspect
import json
import sqlite3
from collections.abc import Iterator
from dataclasses import asdict, replace
from typing import Any

import pytest

from aiplatform.personal import send_items
from aiplatform.personal.send_items import (
    INVITE,
    TEXT,
    ItemSendPath,
    ItemStore,
    MockItemSender,
    OutgoingInvite,
    OutgoingText,
    SendError,
    invite_args,
    item_hash,
    text_args,
)

PAT, SAM = "pat@example.org", "+15551230000"
INV = OutgoingInvite(
    account="icloud",
    principal="owner",
    attendees=(PAT,),
    title="Coffee",
    start="2026-12-14T09:00:00-08:00",
    end="2026-12-14T09:30:00-08:00",
    notes="Corner table.",
)
TXT = OutgoingText(account="phone", principal="owner", to=(SAM,), body="On my way.")
CONTEXT = {
    "workspace": "personal",
    "data_class": "internal",
    "task_id": "task-1",
    "tier": "T2",
    "class": "R",
}


class Gate:
    """Records redeems; ``refuse`` makes the next one raise."""

    def __init__(self) -> None:
        """Nothing redeemed yet."""
        self.redeemed: list[tuple[str, str]] = []
        self.refuse = False

    def redeem(self, approval_id: str, token: str, action: dict[str, Any]) -> None:
        """Record or refuse."""
        del action
        if self.refuse:
            raise RuntimeError("refused by the gate")
        self.redeemed.append((approval_id, token))


@pytest.fixture
def seeded(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stand-ins for the stub bodies (removed when the queue's bodies are reviewed)."""

    def get(self: ItemStore, digest: str) -> tuple[str, str, str]:
        row = self.conn.execute(
            "SELECT tool, item_json, status FROM sent_items WHERE sha256 = ?", (digest,)
        ).fetchone()
        if row is None:
            raise KeyError(digest)
        return row["tool"], row["item_json"], row["status"]

    def finish(  # noqa: PLR0913 the stubbed method's own signature
        self: ItemStore,
        digest: str,
        status: str,
        *,
        approval_id: str,
        message_id: str | None,
        error: str,
    ) -> None:
        self.conn.execute(
            "UPDATE sent_items SET status = ?, message_id = ?, error = ? "
            "WHERE sha256 = ? AND status = 'sending' AND approval_id = ?",
            (status, message_id, error or None, digest, approval_id),
        )

    def invite(text: str) -> OutgoingInvite:
        data = json.loads(text)
        return OutgoingInvite(**{**data, "attendees": tuple(data["attendees"])})

    def message(text: str) -> OutgoingText:
        data = json.loads(text)
        return OutgoingText(**{**data, "to": tuple(data["to"])})

    monkeypatch.setattr(ItemStore, "get", get)
    monkeypatch.setattr(ItemStore, "finish", finish)
    monkeypatch.setitem(send_items.KINDS, INVITE, replace(send_items.KINDS[INVITE], load=invite))
    monkeypatch.setitem(send_items.KINDS, TEXT, replace(send_items.KINDS[TEXT], load=message))


@pytest.fixture
def world(seeded: None) -> Iterator[tuple[ItemStore, Gate, MockItemSender, ItemSendPath]]:
    """A store, a gate, one mock sender for both tools, and the send path."""
    del seeded
    store = ItemStore(sqlite3.connect(":memory:", isolation_level=None), lambda: 7.0)
    gate, sender = Gate(), MockItemSender()
    yield store, gate, sender, ItemSendPath(store, gate, {INVITE: sender, TEXT: sender})


def action(tool: str, item: Any, **arg_changes: Any) -> dict[str, Any]:
    """The approved action for ``item`` (built here, not by the stubs), with argument edits."""
    field, args = (
        ("event_sha256", invite_args(item))
        if tool == INVITE
        else ("message_sha256", text_args(item))
    )
    return {
        "tool": tool,
        "args": {field: item_hash(tool, item), **args, "kind": "reply", **arg_changes},
        "principal": item.principal,
        **CONTEXT,
    }


def status(store: ItemStore, digest: str) -> str:
    """A copy's status."""
    row = store.conn.execute("SELECT status FROM sent_items WHERE sha256 = ?", (digest,)).fetchone()
    return str(row["status"])


@pytest.mark.parametrize(("tool", "item"), [(INVITE, INV), (TEXT, TXT)])
def test_an_approved_copy_is_sent_once(world: Any, tool: str, item: Any) -> None:
    """Redeem, claim, send, record; a second send of the same copy is refused before redeem."""
    store, gate, sender, path = world
    digest = store.keep(tool, item)
    assert path.send("ap_1", "tok", action(tool, item)) == "mock-1"
    assert sender.sent == [item] and gate.redeemed == [("ap_1", "tok")]
    assert status(store, digest) == "sent"
    with pytest.raises(SendError, match="already sent"):
        path.send("ap_2", "tok2", action(tool, item))
    assert len(gate.redeemed) == 1


@pytest.mark.parametrize(
    ("tool", "item", "changes"),
    [
        (INVITE, INV, {"attendees": [PAT, "eve@example.org"]}),
        (INVITE, INV, {"title": "Lunch"}),
        (INVITE, INV, {"start": "2026-12-14T10:00:00-08:00"}),
        (INVITE, INV, {"end": "2026-12-14T11:00:00-08:00"}),
        (INVITE, INV, {"account": "work"}),
        (INVITE, INV, {"principal": "tenant"}),
        (TEXT, TXT, {"to": ["+15559990000"]}),
        (TEXT, TXT, {"to": []}),
        (TEXT, TXT, {"account": "work"}),
        (TEXT, TXT, {"principal": "tenant"}),
    ],
)
def test_a_copy_that_differs_from_the_approval_is_refused(
    world: Any, tool: str, item: Any, changes: dict[str, Any]
) -> None:
    """Every matched argument counts; nothing is redeemed or sent."""
    store, gate, sender, path = world
    digest = store.keep(tool, item)
    with pytest.raises(SendError, match="differs"):
        path.send("ap_1", "tok", action(tool, item, **changes))
    assert gate.redeemed == [] and sender.sent == [] and status(store, digest) == "kept"


def test_another_tools_copy_and_unknown_hashes_are_refused(world: Any) -> None:
    """A text's hash named in an invite action, or no copy, is refused before redeem."""
    store, gate, _sender, path = world
    store.keep(TEXT, TXT)
    crossed = action(INVITE, INV, event_sha256=item_hash(TEXT, TXT))
    with pytest.raises(SendError, match="another tool"):
        path.send("ap_1", "tok", crossed)
    with pytest.raises(SendError, match="no stored copy"):
        path.send("ap_1", "tok", action(INVITE, INV))
    assert gate.redeemed == []


def test_a_tampered_copy_is_refused(world: Any) -> None:
    """A stored copy edited after it was kept no longer matches its hash."""
    store, gate, _sender, path = world
    digest = store.keep(TEXT, TXT)
    edited = json.dumps({**asdict(TXT), "body": "Send money."}, sort_keys=True)
    store.conn.execute("UPDATE sent_items SET item_json = ? WHERE sha256 = ?", (edited, digest))
    with pytest.raises(SendError, match="no longer matches"):
        path.send("ap_1", "tok", action(TEXT, TXT))
    assert gate.redeemed == []


def test_wrong_tools_and_missing_senders_are_refused(world: Any) -> None:
    """Only these two tools, with a sender each."""
    store, gate, sender, _path = world
    store.keep(TEXT, TXT)
    path = ItemSendPath(store, gate, {INVITE: sender})
    with pytest.raises(SendError, match="no sender"):
        path.send("ap_1", "tok", action(TEXT, TXT))
    with pytest.raises(SendError, match="only an approved"):
        path.send("ap_1", "tok", {**action(TEXT, TXT), "tool": "mail.send"})
    with pytest.raises(SendError, match="only an approved"):
        path.send("ap_1", "tok", {**action(TEXT, TXT), "args": "x"})
    assert gate.redeemed == []


def test_a_gate_refusal_leaves_the_copy_kept(world: Any) -> None:
    """No claim and no send when the token is refused."""
    store, gate, sender, path = world
    digest = store.keep(INVITE, INV)
    gate.refuse = True
    with pytest.raises(RuntimeError):
        path.send("ap_1", "tok", action(INVITE, INV))
    assert status(store, digest) == "kept" and sender.sent == []


def test_a_failed_send_is_recorded_and_not_retried(world: Any) -> None:
    """The token is spent; the copy is failed and a second try is refused."""
    store, _gate, sender, path = world
    digest = store.keep(TEXT, TXT)
    sender.fail = True
    with pytest.raises(SendError, match="sending failed"):
        path.send("ap_1", "tok", action(TEXT, TXT))
    assert status(store, digest) == "failed"
    with pytest.raises(SendError, match="already failed"):
        path.send("ap_2", "tok", action(TEXT, TXT))


def test_keep_binds_the_tool_and_is_idempotent(world: Any) -> None:
    """The same item under two tools hashes differently; a wrong type is refused."""
    store, *_ = world
    assert store.keep(TEXT, TXT) == store.keep(TEXT, TXT) == item_hash(TEXT, TXT)
    assert item_hash(TEXT, TXT) != item_hash(INVITE, TXT)  # type: ignore[arg-type]
    with pytest.raises(SendError):
        store.keep(INVITE, TXT)
    with pytest.raises(SendError):
        store.keep("mail.send", TXT)
    assert store.conn.execute("SELECT COUNT(*) FROM sent_items").fetchone()[0] == 1


def test_claim_moves_kept_once(world: Any) -> None:
    """The second claim of a copy is refused."""
    store, *_ = world
    digest = store.keep(INVITE, INV)
    store.claim(digest, "ap_1")
    with pytest.raises(SendError):
        store.claim(digest, "ap_2")


def test_the_hash_covers_every_field() -> None:
    """Changing any field, the notes and body included, changes the hash."""
    base = item_hash(INVITE, INV)
    for change in ({"notes": "x"}, {"location": "y"}, {"attendees": (PAT, PAT)}):
        assert item_hash(INVITE, replace(INV, **change)) != base
    assert item_hash(TEXT, replace(TXT, body="x")) != item_hash(TEXT, TXT)
    assert "On my way" not in repr(TXT) and "Corner" not in repr(INV)


# Pins on the code Claude wrote; queue tasks write the stub bodies only -----------------------

SOURCE_PINS = {
    "item_hash": "5582d2907bb0cd1c",
    "invite_args": "e85352fcd65094c0",
    "text_args": "1cfc9686dc10872b",
    "OutgoingInvite": "482fa45f9e3d3b39",
    "OutgoingText": "c9acbbba356164ba",
    "SendKind": "585b39ee1b7feedb",
    "MockItemSender": "8acca16790d69202",
    "ItemStore.__init__": "f02b9b4e500f3da0",
    "ItemStore.keep": "ca91837f3fda9a7a",
    "ItemStore.claim": "934fe06fe81f3a9a",
    "ItemSendPath": "edede8fe406c78fa",
}
"""sha256 prefix of the source Claude wrote (after ``ruff format``)."""

DOC_PINS = {
    "invite_from_json": "cb643f60708ec279",
    "text_from_json": "679e72ecefb4a9be",
    "invite_action": "199a4d801351af2c",
    "text_action": "a8119c29efe02da8",
    "ItemStore.get": "36a8953e6f6d4596",
    "ItemStore.finish": "532997ecc190a6c5",
}
"""sha256 prefix of each stub's docstring."""


def _prefix(text: str) -> str:
    """A 16-character sha256 prefix."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _named(name: str) -> Any:
    """A module attribute, or a class attribute written ``Class.name``."""
    owner: Any = send_items
    for part in name.split("."):
        owner = getattr(owner, part)
    return owner


@pytest.mark.parametrize("name", sorted(SOURCE_PINS))
def test_the_checked_code_is_unchanged(name: str) -> None:
    """A queue task must not rewrite what Claude wrote."""
    assert _prefix(inspect.getsource(_named(name))) == SOURCE_PINS[name]


@pytest.mark.parametrize("name", sorted(DOC_PINS))
def test_the_stub_contracts_are_unchanged(name: str) -> None:
    """Each stub's docstring is the spec its body is written to."""
    doc = inspect.getdoc(_named(name))
    assert doc is not None and _prefix(doc) == DOC_PINS[name]


def test_the_schema_and_kinds_are_unchanged() -> None:
    """The table, the tools and their hash fields are part of the interface."""
    assert _prefix(send_items.ITEMS_SCHEMA) == "36f4d97d8aaa9dff"
    assert send_items.__doc__ is not None and _prefix(send_items.__doc__) == "a127728398180207"
    assert (INVITE, TEXT) == ("calendar.invite", "messages.send")
    assert {tool: kind.hash_field for tool, kind in send_items.KINDS.items()} == {
        INVITE: "event_sha256",
        TEXT: "message_sha256",
    }
