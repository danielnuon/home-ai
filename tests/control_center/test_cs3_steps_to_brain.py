"""Steps to Brain: tool turns under replies become steps in the view (spec cs3)."""

from collections.abc import Iterator
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from aiplatform.pipeline_engine.standin import StandInEngine
from control_center.app import create_app
from control_center.backends.engine.chat import EngineLeadChat
from control_center.contract.today import ChatStep
from control_center.events import EventBus
from tests.aiplatform.test_front_door import (
    chat,
    engine,
    turns,
    wait_idle,
)
from tests.control_center.conftest import make_config
from tests.control_center.test_engine_chat import settled


@pytest.fixture
def engine_client() -> Iterator[TestClient]:
    """A client of Brain with web chat and Models on the stand-in engine."""
    app = create_app(replace(make_config(), engine="standin"))
    with TestClient(app) as test_client:
        token = test_client.get("/api/v1/session").json()["csrf_token"]
        test_client.headers["X-CSRF-Token"] = token
        yield test_client


def test_reply_has_two_steps_after_adding_tool_turns() -> None:
    """After a plain chat, adding two tool turns under the reply gives two steps."""
    e: StandInEngine = engine()
    thread_id = chat(e, "Hello")
    wait_idle(e, thread_id)

    # Get the turns to find the reply
    turn_list = turns(e, thread_id)
    owner_view = turn_list[0]
    reply_view = turn_list[1]
    reply_id = reply_view["id"]

    # Get session
    sessions = e.store.sessions(thread_id)
    session = sessions[0]

    # Add two tool turns under the reply with proper JSON for counted
    e.store.add_turn(session, reply_id, "tool", '{"threads": [1,2,3]}', tool="work.status")
    e.store.add_turn(session, reply_id, "tool", '{"threads": [4,5,6,7]}', tool="work.status")

    # Get the view
    view_list = turns(e, thread_id)
    reply_view = view_list[1]
    owner_view = view_list[0]

    # Reply has two steps in order, "Checking your chats"
    assert len(reply_view["steps"]) == 2
    assert reply_view["steps"][0]["doing"] == "Checking your chats"
    assert reply_view["steps"][1]["doing"] == "Checking your chats"
    assert reply_view["steps"][0]["result"] == "3 found"
    assert reply_view["steps"][1]["result"] == "4 found"

    # Owner's message has steps == []
    assert owner_view["steps"] == []


def test_tool_turn_under_owner_shows_on_neither() -> None:
    """A tool turn under the Owner's message shows on neither."""
    e: StandInEngine = engine()
    thread_id = chat(e, "Hello")
    wait_idle(e, thread_id)

    # Get the turns to find the owner and reply
    turn_list = turns(e, thread_id)
    owner_view = turn_list[0]
    reply_view = turn_list[1]
    owner_id = owner_view["id"]

    # Get session
    sessions = e.store.sessions(thread_id)
    session = sessions[0]

    # Add a tool turn under the Owner's message
    e.store.add_turn(session, owner_id, "tool", '{"threads": [1]}', tool="work.status")

    # Get the view
    view_list = turns(e, thread_id)
    owner_view = view_list[0]
    reply_view = view_list[1]

    # Neither the owner nor the reply should have steps
    assert owner_view["steps"] == []
    assert reply_view["steps"] == []


def test_brain_reply_steps_and_owner_empty(engine_client: TestClient) -> None:
    """In Brain, a reply's steps is a list, and an Owner message's is empty."""
    sent = engine_client.post("/api/v1/chat/atlas", json={"text": "Hello"}).json()
    thread = sent["thread"]["id"]
    chat_data = settled(engine_client, "atlas", thread)

    messages = chat_data["messages"]
    owner_msg = messages[0]
    reply_msg = messages[1]

    assert owner_msg["steps"] == []
    assert isinstance(reply_msg["steps"], list)


def test_message_with_one_step_gives_chat_step_doing() -> None:
    """EngineLeadChat._message with a view holding one step gives a ChatMessage."""
    e: StandInEngine = engine()
    thread_id = chat(e, "Hello")
    wait_idle(e, thread_id)

    # Get the turns to find the reply
    turn_list = turns(e, thread_id)
    reply_view = turn_list[1]
    reply_id = reply_view["id"]

    # Get session
    sessions = e.store.sessions(thread_id)
    session = sessions[0]

    # Add one tool turn under the reply
    e.store.add_turn(session, reply_id, "tool", '{"threads": [1]}', tool="work.status")

    # Get the view
    view_list = turns(e, thread_id)
    reply_view = view_list[1]

    # Build a ChatMessage from the view
    chat_handler = EngineLeadChat(
        endpoints=e.endpoints,
        bus=EventBus(),
    )

    msg = chat_handler._message("atlas", thread_id, reply_view)

    assert len(msg.steps) == 1
    assert isinstance(msg.steps[0], ChatStep)
    assert msg.steps[0].doing == "Checking your chats"


def test_stopped_empty_reply_branching() -> None:
    """A stopped empty reply beside a finished one: finished one's siblings is [] and branch is 1.

    A stopped reply with words still counts as a branch.
    """
    e: StandInEngine = engine()
    thread_id = chat(e, "Hello")
    wait_idle(e, thread_id)

    turn_list = turns(e, thread_id)
    reply_view = turn_list[1]
    reply_id = reply_view["id"]
    owner_view = turn_list[0]
    owner_id = owner_view["id"]

    sessions = e.store.sessions(thread_id)
    session = sessions[0]

    # Create a stopped empty reply (a sibling of the finished reply)
    e.store.add_turn(session, owner_id, "lead", "", state="stopped")

    # Now get the view for the finished reply
    view_list = turns(e, thread_id)

    # Find the finished reply using next()
    finished = next(v for v in view_list if v["id"] == reply_id)
    # Finished reply's siblings is [] (stopped empty excluded) and branch is 1
    assert finished["siblings"] == []
    assert finished["branch"] == 1

    # A stopped reply with words still counts as a branch
    # Add a stopped reply with words as another sibling
    stopped_words_id = e.store.add_turn(session, owner_id, "lead", "some words", state="stopped").id

    # Now get the view again
    view_list2 = turns(e, thread_id)

    # The finished reply now has the stopped-with-words in siblings
    finished2 = next(v for v in view_list2 if v["id"] == reply_id)
    assert len(finished2["siblings"]) == 2
    assert finished2["branch"] == 1

    # The stopped-with-words reply has both in siblings
    thread2 = e.store.thread(thread_id)
    thread2["head_turn"] = stopped_words_id
    shown_words = e.endpoints._branch_on_show(thread2)
    stopped_words = next(v for v in shown_words if v["id"] == stopped_words_id)
    assert len(stopped_words["siblings"]) == 2
    assert stopped_words["branch"] == 2


def test_stopped_empty_lead_then_finished_reply() -> None:
    """An empty stopped lead then a finished reply beside it: use next() to select each row."""
    e: StandInEngine = engine()
    thread_id = chat(e, "Hello")
    wait_idle(e, thread_id)

    turn_list = turns(e, thread_id)
    reply_view = turn_list[1]
    reply_id = reply_view["id"]
    owner_view = turn_list[0]
    owner_id = owner_view["id"]

    sessions = e.store.sessions(thread_id)
    session = sessions[0]

    # Create a stopped empty lead reply (a sibling of the finished reply)
    empty_id = e.store.add_turn(session, owner_id, "lead", "", state="stopped").id

    # Get the thread dict with head_turn set to the stopped turn id
    thread = e.store.thread(thread_id)
    thread["head_turn"] = empty_id

    # Show the stopped empty reply
    shown = e.endpoints._branch_on_show(thread)
    empty_shown = next(v for v in shown if v["id"] == empty_id)
    assert empty_shown["siblings"] == [reply_id, empty_id]
    assert empty_shown["branch"] == 2

    # Separately show the finished reply
    thread["head_turn"] = reply_id
    shown2 = e.endpoints._branch_on_show(thread)
    finished_shown = next(v for v in shown2 if v["id"] == reply_id)
    assert finished_shown["siblings"] == []
    assert finished_shown["branch"] == 1


def test_stopped_empty_lead_between_finished_replies() -> None:
    """Three siblings: finished, empty stopped, finished; branch 2 on shown stopped."""
    e: StandInEngine = engine()
    thread_id = chat(e, "Hello")
    wait_idle(e, thread_id)

    turn_list = turns(e, thread_id)
    reply_view = turn_list[1]
    reply_id = reply_view["id"]
    owner_view = turn_list[0]
    owner_id = owner_view["id"]

    sessions = e.store.sessions(thread_id)
    session = sessions[0]

    # Create an empty stopped lead (middle sibling)
    empty_id = e.store.add_turn(session, owner_id, "lead", "", state="stopped").id

    # Create another finished lead (last sibling)
    finished_2_id = e.store.add_turn(
        session,
        owner_id,
        "lead",
        "words",
    ).id

    # Show the empty stopped lead: all three in creation order, branch 2
    thread = e.store.thread(thread_id)
    thread["head_turn"] = empty_id
    shown = e.endpoints._branch_on_show(thread)
    empty_shown = next(v for v in shown if v["id"] == empty_id)
    assert empty_shown["siblings"] == [reply_id, empty_id, finished_2_id]
    assert empty_shown["branch"] == 2

    # Show the last finished lead: only the two finished replies, branch 2
    thread["head_turn"] = finished_2_id
    shown2 = e.endpoints._branch_on_show(thread)
    finished_2_shown = next(v for v in shown2 if v["id"] == finished_2_id)
    assert finished_2_shown["siblings"] == [reply_id, finished_2_id]
    assert finished_2_shown["branch"] == 2
