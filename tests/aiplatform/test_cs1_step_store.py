"""Tests for WorkStore.leaf skipping tool turns and WorkStore.steps (spec 15.9.8)."""

import sqlite3

import pytest

from aiplatform.pipeline_engine.store import WorkStore

from .test_front_door import UID, chat, engine, turns, wait_idle


@pytest.fixture
def store():
    """A fresh in-memory WorkStore."""
    return WorkStore(sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False))


@pytest.fixture
def thread(store):
    """Open a thread and a lead session."""
    thread_id = store.open_thread("atlas", "Test")
    session = store.lead_session(thread_id, "full", "web")
    return thread_id, session


def test_leaf_skips_tool_turns_when_tool_parent_is_owner(store, thread):
    """Owner turn, then its lead reply, then a tool turn whose parent is the Owner turn:
    leaf(thread, owner.id) is the reply.
    """
    thread_id, session = thread
    owner = store.add_turn(session, None, "owner", "Hello")
    reply = store.add_turn(session, owner.id, "lead", "Hi there")
    tool = store.add_turn(session, owner.id, "tool", "tool output", tool="tool_call")

    assert store.leaf(thread_id, owner.id) == reply.id
    assert store.leaf(thread_id, reply.id) == reply.id
    assert store.leaf(thread_id, tool.id) == reply.id


def test_leaf_skips_tool_turns_when_tool_parent_is_reply(store, thread):
    """The same with the tool turn's parent being the reply:
    leaf of the owner turn and of the reply are both the reply.
    """
    thread_id, session = thread
    owner = store.add_turn(session, None, "owner", "Hello")
    reply = store.add_turn(session, owner.id, "lead", "Hi there")
    tool = store.add_turn(session, reply.id, "tool", "tool output", tool="tool_call")

    assert store.leaf(thread_id, owner.id) == reply.id
    assert store.leaf(thread_id, reply.id) == reply.id
    assert store.leaf(thread_id, tool.id) == reply.id


def test_leaf_second_newer_reply_wins(store, thread):
    """Two replies to one Owner turn, the second newer: leaf is the second;
    leaf of the first is the first.
    """
    thread_id, session = thread
    owner = store.add_turn(session, None, "owner", "Hello")
    reply1 = store.add_turn(session, owner.id, "lead", "Reply 1")
    reply2 = store.add_turn(session, owner.id, "lead", "Reply 2")

    assert store.leaf(thread_id, owner.id) == reply2.id
    assert store.leaf(thread_id, reply1.id) == reply1.id
    assert store.leaf(thread_id, reply2.id) == reply2.id


def test_leaf_following_owner_turn(store, thread):
    """A following Owner turn under the reply, with tool turns under the reply added later:
    leaf is the following Owner turn.
    """
    thread_id, session = thread
    owner1 = store.add_turn(session, None, "owner", "Hello")
    reply = store.add_turn(session, owner1.id, "lead", "Hi there")
    tool = store.add_turn(session, reply.id, "tool", "tool output", tool="tool_call")
    owner2 = store.add_turn(session, reply.id, "owner", "Follow-up")

    assert store.leaf(thread_id, owner1.id) == owner2.id
    assert store.leaf(thread_id, reply.id) == owner2.id
    assert store.leaf(thread_id, tool.id) == owner2.id
    assert store.leaf(thread_id, owner2.id) == owner2.id


def test_steps_reply_tool_turns_oldest_first(store, thread):
    """steps(reply) gives only the tool turns under that reply, oldest first."""
    _thread_id, session = thread
    owner = store.add_turn(session, None, "owner", "Hello")
    reply = store.add_turn(session, owner.id, "lead", "Hi there")
    tool1 = store.add_turn(session, reply.id, "tool", "first", tool="t1")
    tool2 = store.add_turn(session, reply.id, "tool", "second", tool="t2")
    # Add an Owner turn under the reply to ensure steps doesn't return it
    store.add_turn(session, reply.id, "owner", "Follow-up")

    steps = store.steps(reply.id)
    assert [s.id for s in steps] == [tool1.id, tool2.id]
    assert [s.tool for s in steps] == ["t1", "t2"]


def test_steps_another_reply_not_included(store, thread):
    """Another reply's tool turns are not in the first reply's steps."""
    _thread_id, session = thread
    owner = store.add_turn(session, None, "owner", "Hello")
    reply1 = store.add_turn(session, owner.id, "lead", "Reply 1")
    reply2 = store.add_turn(session, owner.id, "lead", "Reply 2")
    tool1 = store.add_turn(session, reply1.id, "tool", "tool for reply1", tool="t1")
    tool2 = store.add_turn(session, reply2.id, "tool", "tool for reply2", tool="t2")

    steps1 = store.steps(reply1.id)
    steps2 = store.steps(reply2.id)
    assert [s.id for s in steps1] == [tool1.id]
    assert [s.id for s in steps2] == [tool2.id]


def test_steps_no_tool_turns(store, thread):
    """A reply without any tool turns gives []."""
    _thread_id, session = thread
    owner = store.add_turn(session, None, "owner", "Hello")
    reply = store.add_turn(session, owner.id, "lead", "Hi there")

    assert store.steps(reply.id) == []


def test_engine_switch_shows_first_owner_and_reply():
    """Through the engine: ask a question, edit it, then chat.switch to the first Owner
    message: the messages shown are the first question and its reply.
    """
    e = engine()
    thread_id = chat(e, "What is the status of work?")
    owner, _reply = turns(e, thread_id)

    # Edit the first owner message (creates a sibling turn with new text)
    e.endpoints.handle(
        UID,
        {"op": "chat.edit", "lead": "atlas", "thread": thread_id, "turn": owner["id"],
         "text": "Hello"},
    )  # fmt: skip
    wait_idle(e, thread_id)

    # The first owner message is now the edited one
    shown = turns(e, thread_id)
    new_owner = shown[0]
    assert new_owner["text"] == "Hello"

    # Switch to the first Owner message (the original question)
    e.endpoints.handle(
        UID,
        {"op": "chat.switch", "lead": "atlas", "thread": thread_id, "turn": owner["id"]},
    )
    wait_idle(e, thread_id)

    # The messages shown are the first question and its reply
    shown = turns(e, thread_id)
    assert len(shown) == 2
    assert shown[0]["text"] == "What is the status of work?"
    assert shown[1]["text"] == _reply["text"]
