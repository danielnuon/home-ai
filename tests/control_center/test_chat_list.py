"""The chat list through Brain's API (decision 272): pin, rename, archive, delete, put back."""

from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from control_center.backends.engine.chat import EngineLeadChat
from control_center.events import EventBus

CHAT = "/api/v1/chat/atlas"
THREAD = "TH-0216"


def ids(items: list[dict[str, Any]]) -> list[str]:
    """The ids of the threads in one of the lists."""
    return [item["id"] for item in items]


def test_a_chat_is_renamed_and_pinned(client: TestClient) -> None:
    """The new name and the pin are in the list that comes back; an empty name is refused."""
    renamed = client.put(f"{CHAT}/{THREAD}/title", json={"title": "  Passport "}).json()
    pinned = client.put(f"{CHAT}/{THREAD}/pinned", json={"pinned": True}).json()
    (chat,) = [t for t in pinned["threads"] if t["id"] == THREAD]
    assert (chat["title"], chat["pinned"]) == ("Passport", True)
    assert ids(renamed["threads"]) == ids(pinned["threads"])
    assert client.put(f"{CHAT}/{THREAD}/title", json={"title": "  "}).status_code == 409


def test_an_archived_chat_leaves_the_list_until_it_is_put_back(client: TestClient) -> None:
    """Archived chats stand apart, with nothing about being deleted."""
    away = client.post(f"{CHAT}/{THREAD}/archive").json()
    assert THREAD not in ids(away["threads"])
    assert THREAD in ids(away["put_away"]["archived"])
    back = client.post(f"{CHAT}/{THREAD}/put-back").json()
    assert THREAD in ids(back["threads"])
    assert THREAD not in ids(back["put_away"]["archived"])


def test_only_a_deleted_chat_can_be_deleted_for_good(client: TestClient) -> None:
    """Deleting keeps the chat 30 days; deleting it for good is refused before that step."""
    assert client.post(f"{CHAT}/{THREAD}/purge").status_code == 409
    away = client.post(f"{CHAT}/{THREAD}/delete").json()
    assert THREAD not in ids(away["threads"])
    assert ids([d["thread"] for d in away["put_away"]["deleted"]]) == [THREAD]
    gone = client.post(f"{CHAT}/{THREAD}/purge").json()
    assert THREAD not in ids(gone["threads"])
    assert gone["put_away"]["deleted"] == []
    assert client.post(f"{CHAT}/{THREAD}/put-back").status_code == 404


@pytest.mark.parametrize("change", ["archive", "put-back", "delete", "purge"])
def test_a_chat_of_another_lead_is_not_found(client: TestClient, change: str) -> None:
    """A lead's address reaches only its own chats."""
    assert client.post(f"/api/v1/chat/spark/{THREAD}/{change}").status_code == 404


class Endpoints:
    """Answers `chat.threads` with the keys the test gives it, and records every operation."""

    def __init__(self, **answer: Any) -> None:
        """Answer with these keys besides the empty list."""
        self.answer = answer
        self.asked: list[dict[str, Any]] = []
        self.loop = SimpleNamespace(listeners=[])

    def handle(self, _uid: int, request: dict[str, Any]) -> dict[str, Any]:
        """Record and answer."""
        self.asked.append(request)
        return {"ok": True, "threads": []} | self.answer


def engine_chat(endpoints: Endpoints) -> EngineLeadChat:
    """Brain's chat on an engine that is only `endpoints`."""
    return EngineLeadChat(endpoints, EventBus())  # type: ignore[arg-type]


def test_the_page_offers_nothing_until_the_engine_can_do_it() -> None:
    """`put_away` is None from an engine without the operations, so Brain shows no menu for them."""
    assert engine_chat(Endpoints()).thread("atlas").put_away is None


def test_an_engine_that_keeps_chats_answers_where_they_are() -> None:
    """The engine's views become the archived and deleted lists, and a change asks for its op."""
    view = {
        "id": "TH-1",
        "title": "Paint",
        "lead": "atlas",
        "kind": "conversation",
        "state": "idle",
        "data_class": "internal",
        "temporary": False,
        "learn": True,
        "pinned": True,
        "parent_thread": None,
        "created": "2026-12-01T10:00:00+00:00",
        "last_activity": "2026-12-02T10:00:00+00:00",
        "outcome": None,
        "resolved_at": None,
        "archived_at": None,
        "blocked_code": None,
        "waiting_on": None,
        "sessions": [],
    }
    deleted = view | {"id": "TH-2", "gone_at": "2027-01-01T10:00:00+00:00"}
    endpoints = Endpoints(
        put_away={"archived": [view], "deleted": [deleted], "keep_days": 30}, gone=["TH-3"]
    )
    chat = engine_chat(endpoints)
    away = chat.pin("atlas", "TH-1", True).put_away
    assert away is not None
    assert [(t.id, t.pinned) for t in away.archived] == [("TH-1", True)]
    assert [(d.thread.id, d.gone_at.year) for d in away.deleted] == [("TH-2", 2027)]
    assert endpoints.asked[0] == {
        "op": "chat.pin",
        "lead": "atlas",
        "thread": "TH-1",
        "pinned": True,
    }
    assert chat.sweep() is True
