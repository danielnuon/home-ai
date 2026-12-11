"""Property tests: a send never goes out unless it matches its approval."""

import sqlite3
from typing import Any

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from aiplatform.personal.send_items import (
    INVITE,
    TEXT,
    ItemSendPath,
    ItemStore,
    MockItemSender,
    OutgoingInvite,
    OutgoingText,
    SendError,
    invite_action,
    text_action,
)

INV = OutgoingInvite(
    account="icloud",
    principal="owner",
    attendees=("pat@example.org",),
    title="Coffee",
    start="2026-12-14T09:00:00-08:00",
    end="2026-12-14T09:30:00-08:00",
)
TXT = OutgoingText(account="phone", principal="owner", to=("+15551230000",), body="Hi")
CONTEXT = {
    "workspace": "personal",
    "data_class": "internal",
    "task_id": "t",
    "tier": "T2",
    "class": "R",
}


class Gate:
    """Counts redeems."""

    def __init__(self) -> None:
        """None yet."""
        self.redeemed = 0

    def redeem(self, approval_id: str, token: str, action: dict[str, Any]) -> None:
        """Count one."""
        del approval_id, token, action
        self.redeemed += 1


def world() -> tuple[ItemStore, Gate, MockItemSender, ItemSendPath]:
    """A fresh store with both copies kept, a gate, a sender and the send path."""
    store = ItemStore(sqlite3.connect(":memory:", isolation_level=None), lambda: 7.0)
    store.keep(INVITE, INV)
    store.keep(TEXT, TXT)
    gate, sender = Gate(), MockItemSender()
    return store, gate, sender, ItemSendPath(store, gate, {INVITE: sender, TEXT: sender})


INVITE_KEYS = ("event_sha256", "account", "principal", "attendees", "title", "start", "end")
TEXT_KEYS = ("message_sha256", "account", "principal", "to")


@given(
    st.sampled_from(INVITE_KEYS),
    st.one_of(st.text(), st.lists(st.text(), max_size=3)),
)
def test_invite_tampered_arg_raises_send_error(key: str, value: Any) -> None:
    """Tampering any invite arg raises SendError with no redeem or send."""
    _store, gate, sender, path = world()
    action = invite_action(INV, "invitation", CONTEXT)

    if key == "attendees":
        assume(isinstance(value, list))
        assume(value != list(INV.attendees))
    else:
        assume(isinstance(value, str))
        assume(value != str(action["args"][key]))

    action["args"][key] = value
    with pytest.raises(SendError):
        path.send("aid", "tok", action)
    assert gate.redeemed == 0
    assert sender.sent == []


@given(
    st.sampled_from(TEXT_KEYS),
    st.one_of(st.text(), st.lists(st.text(), max_size=3)),
)
def test_text_tampered_arg_raises_send_error(key: str, value: Any) -> None:
    """Tampering any text arg raises SendError with no redeem or send."""
    _store, gate, sender, path = world()
    action = text_action(TXT, "reply", CONTEXT)

    if key == "to":
        assume(isinstance(value, list))
        assume(value != list(TXT.to))
    else:
        assume(isinstance(value, str))
        assume(value != str(action["args"][key]))

    action["args"][key] = value
    with pytest.raises(SendError):
        path.send("aid", "tok", action)
    assert gate.redeemed == 0
    assert sender.sent == []


def test_unchanged_actions_send_once_and_second_fails() -> None:
    """Sending unchanged actions succeeds once; a second send raises SendError."""
    _store, gate, sender, path = world()
    invite_action_obj = invite_action(INV, "invitation", CONTEXT)
    text_action_obj = text_action(TXT, "reply", CONTEXT)
    path.send("aid1", "tok1", invite_action_obj)
    assert gate.redeemed == 1
    assert len(sender.sent) == 1
    path.send("aid2", "tok2", text_action_obj)
    assert gate.redeemed == 2
    assert len(sender.sent) == 2
    with pytest.raises(SendError):
        path.send("aid3", "tok3", invite_action_obj)
    assert gate.redeemed == 2
    with pytest.raises(SendError):
        path.send("aid4", "tok4", text_action_obj)
    assert gate.redeemed == 2


@given(st.text())
def test_unknown_tool_raises_send_error(tool: str) -> None:
    """Any tool other than the two raises SendError with no redeem."""
    _store, gate, _sender, path = world()
    assume(tool not in (INVITE, TEXT))
    action = {"tool": tool, "args": {"kind": "test"}}
    with pytest.raises(SendError):
        path.send("aid", "tok", action)
    assert gate.redeemed == 0


@given(st.text())
def test_swapped_hash_raises_send_error(hash_value: str) -> None:
    """Swapping the hash fields (invite action naming the text's hash) raises SendError."""
    _store, gate, _sender, path = world()
    action = invite_action(INV, "invitation", CONTEXT)
    text_action_obj = text_action(TXT, "reply", CONTEXT)
    text_hash = text_action_obj["args"]["message_sha256"]
    action["args"]["event_sha256"] = text_hash
    with pytest.raises(SendError):
        path.send("aid", "tok", action)
    assert gate.redeemed == 0
