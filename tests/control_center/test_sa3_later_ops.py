"""Check saving an interruption and resuming it once through Brain."""

import os

from fastapi.testclient import TestClient

from aiplatform.pipeline_engine.lead_loop import TurnRequest
from tests.aiplatform.test_sa2_send_after import asking, start, until
from tests.control_center import test_engine_chat  # noqa: F401
from tests.control_center.test_engine_chat import settled

pytest_plugins = ["tests.control_center.test_engine_chat"]


def test_save_and_resume_later() -> None:
    """Save a message while a reply is held, then send it after releasing."""
    parts, model, thread = start()
    reply_a, done_a = asking(parts, model, thread, "A")
    # While A's answer is held, submit B using owner_b, reply_b, done_b
    owner_b, _reply_b, done_b = parts.loop.submit(TurnRequest(thread, "B"))
    # Release A once, await its future and acquire the B started signal
    model.go.release(1)
    done_a.result(5)
    assert model.started.acquire(timeout=5)
    # Check A reply is stopped
    reply_a_turn = parts.store.turn(reply_a.id)
    assert reply_a_turn is not None
    assert reply_a_turn.state == "stopped"
    # While B is held call chat.later with turn=owner_b.id
    uid = os.getuid()
    result = parts.endpoints.handle(
        uid, {"op": "chat.later", "thread": thread, "turn": owner_b.id, "lead": "atlas"}
    )
    assert result == {"ok": True, "thread_id": thread}
    # Let B's interrupted reply go once, await done_b then acquire the new started signal
    model.go.release(1)
    done_b.result(5)
    assert model.started.acquire(timeout=5)
    # Release twice, until four model calls and not busy
    model.go.release(1)
    model.go.release(1)
    until(lambda: len(model.asked) == 4 and not parts.loop.busy(thread))
    assert model.asked == ["A", "B", "A", "B"]
    turns_list = list(parts.store.turns(thread))
    visible = [(t.author, t.text) for t in turns_list if t.text]
    assert visible == [("owner", "A"), ("lead", "Fine."), ("owner", "B"), ("lead", "Fine.")]


def test_web_chat_later(engine_client: TestClient) -> None:
    """Use the test client POST /api/v1/chat/atlas with text."""
    sent = engine_client.post("/api/v1/chat/atlas", json={"text": "Hello"}).json()
    thread = sent["thread"]["id"]
    chat = settled(engine_client, "atlas", thread)
    assert chat.get("later") == []
    # POST /api/v1/chat/atlas/{thread}/later/nope/send returns 409
    resp = engine_client.post(f"/api/v1/chat/atlas/{thread}/later/nope/send")
    assert resp.status_code == 409
