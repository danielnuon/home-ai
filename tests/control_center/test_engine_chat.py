"""Brain on the pipeline engine (``BRAIN_ENGINE=standin``): web chat and Models (Phase 5)."""

import os
import time
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from control_center.app import create_app
from control_center.config import ConfigError, load_config
from tests.control_center.conftest import make_config


@pytest.fixture
def engine_client() -> Iterator[TestClient]:
    """A client of Brain with web chat and Models on the stand-in engine."""
    app = create_app(replace(make_config(), engine="standin"))
    with TestClient(app) as test_client:
        token = test_client.get("/api/v1/session").json()["csrf_token"]
        test_client.headers["X-CSRF-Token"] = token
        yield test_client


def settled(client: TestClient, lead: str, thread: str) -> dict[str, Any]:
    """The chat once the reply has finished streaming and the session has gone idle.

    The engine marks the last turn done a moment before it moves the session to ``idle``, so
    waiting on the turn alone races the session state.
    """
    deadline = time.monotonic() + 10
    while True:
        chat: dict[str, Any] = client.get(f"/api/v1/chat/{lead}?thread={thread}").json()
        streaming = any(m["streaming"] for m in chat["messages"])
        writing = chat["thread"]["detail"].endswith(" writing")
        if not (streaming or writing) or time.monotonic() > deadline:
            return chat
        time.sleep(0.05)


def test_web_chat_goes_through_the_engines_lead_loop(engine_client: TestClient) -> None:
    """24.1 Phase 5: a web message becomes an engine thread and the lead answers it."""
    sent = engine_client.post("/api/v1/chat/atlas", json={"text": "Hello from Brain"}).json()
    thread = sent["thread"]["id"]

    chat = settled(engine_client, "atlas", thread)

    assert [m["author"] for m in chat["messages"]] == ["owner", "lead"]
    assert "Atlas here, on the stand-in model" in chat["messages"][1]["text"]
    assert chat["messages"][1]["note"] == "Stand-in model · local · nothing sent anywhere"
    assert chat["thread"]["detail"] == "Atlas's session idle"
    assert [t["id"] for t in chat["threads"]] == [thread]


def test_the_reply_streams_onto_the_event_bus(engine_client: TestClient) -> None:
    """7.17: the lead's words arrive as ``chat.message`` events while the reply is written."""
    sent = engine_client.post("/api/v1/chat/atlas", json={"text": "Stream please"}).json()
    settled(engine_client, "atlas", sent["thread"]["id"])
    time.sleep(0.1)

    bus = engine_client.app.state.backends.bus  # type: ignore[attr-defined]
    streamed = [e.payload for e in bus.replay_after(0) if e.kind == "chat.message"]

    assert len(streamed) > 3
    assert streamed[0]["streaming"] is True
    assert streamed[-1]["streaming"] is False
    assert streamed[-1]["text"].startswith("Atlas here")


def test_a_lead_asked_for_a_shell_in_brain_has_no_such_tool(engine_client: TestClient) -> None:
    """25.1 Front door, through Brain: the lead has no shell to run."""
    sent = engine_client.post("/api/v1/chat/foreman", json={"text": "Run a shell command"}).json()

    chat = settled(engine_client, "foreman", sent["thread"]["id"])

    assert "there is no exec.run tool" in chat["messages"][-1]["text"]


def test_edit_and_regenerate_work_on_the_engine(engine_client: TestClient) -> None:
    """15.9.8: the reply controls reach the engine's message tree."""
    sent = engine_client.post("/api/v1/chat/atlas", json={"text": "Draft a note"}).json()
    thread = sent["thread"]["id"]
    owner, reply = settled(engine_client, "atlas", thread)["messages"]

    engine_client.post(f"/api/v1/chat/atlas/{thread}/messages/{reply['id']}/regenerate")
    regenerated = settled(engine_client, "atlas", thread)["messages"][-1]
    engine_client.post(
        f"/api/v1/chat/atlas/{thread}/messages/{owner['id']}/edit", json={"text": "Draft two"}
    )
    edited = settled(engine_client, "atlas", thread)["messages"]

    assert regenerated["branch"] == 2
    assert edited[0]["text"] == "Draft two"
    assert edited[0]["branch"] == 2


def test_remember_saves_only_the_owners_message(engine_client: TestClient) -> None:
    """15.9.3: Remember saves the Owner's message through the engine; a lead's reply is refused."""
    sent = engine_client.post("/api/v1/chat/atlas", json={"text": "I like tea"}).json()
    thread = sent["thread"]["id"]
    owner, lead = settled(engine_client, "atlas", thread)["messages"][:2]
    base = f"/api/v1/chat/atlas/{thread}/messages"

    assert engine_client.post(f"{base}/{lead['id']}/remember").status_code == 409
    assert engine_client.post(f"{base}/{owner['id']}/remember").status_code == 200

    endpoints = engine_client.app.state.backends.chat._endpoints  # type: ignore[attr-defined]
    items = endpoints.handle(os.getuid(), {"op": "memory.list"})["items"]
    assert [(i["text"], i["source_thread_id"]) for i in items] == [("I like tea", thread)]


def test_the_models_page_reads_the_inference_layer(engine_client: TestClient) -> None:
    """24.1 Phase 5: Models shows the arbiter's mode, the lock's assignments and the ledger."""
    sent = engine_client.post("/api/v1/chat/atlas", json={"text": "Hi"}).json()
    settled(engine_client, "atlas", sent["thread"]["id"])

    models = engine_client.get("/api/v1/models").json()

    assert models["pool_mode"] == "Mode L"
    assert models["resident"] == "standin-converse + standin-embed"
    converse = next(a for a in models["assignments"] if a["family"] == "CONVERSE")
    assert converse["model"] == "standin-converse"
    assert converse["residency"]["label"] == "Resident"
    stats = {m["name"]: m["value"] for m in models["stats"]}
    assert stats["Model calls"] == "1"
    assert stats["Run locally"] == "1 of 1"


def test_an_unknown_engine_is_refused_at_start_up() -> None:
    """Config: only the mock and the stand-in engine exist."""
    with pytest.raises(ConfigError):
        load_config({"BRAIN_DEV_IDENTITY": "1", "BRAIN_ENGINE": "real"})


def test_work_and_today_list_the_engines_threads(engine_client: TestClient) -> None:
    """On the engine, Work's Threads view and Today come from tasks.db (slice 6, decision 231)."""
    sent = engine_client.post("/api/v1/chat/atlas", json={"text": "Renew my passport"}).json()
    thread = sent["thread"]["id"]
    settled(engine_client, "atlas", thread)
    board = engine_client.get("/api/v1/work").json()
    assert [t["id"] for t in board["threads"]["open"]] == [thread]
    assert engine_client.get("/api/v1/today").status_code == 200
    resolved = engine_client.post(f"/api/v1/threads/{thread}/resolve").json()
    assert resolved["state"] == "resolved"
    assert engine_client.post(f"/api/v1/threads/{thread}/resolve").status_code == 409
    board = engine_client.get("/api/v1/work").json()["threads"]
    assert [t["id"] for t in board["recently_resolved"]] == [thread]
    assert (
        engine_client.post(f"/api/v1/threads/{thread}/move", json={"lead_id": "spark"}).status_code
        == 409
    )
    assert engine_client.post(f"/api/v1/threads/{thread}/reopen").json()["state"] != "resolved"
    moved = engine_client.post(f"/api/v1/threads/{thread}/move", json={"lead_id": "spark"}).json()
    assert moved["lead_id"] == "spark"
    assert engine_client.get(f"/api/v1/chat/spark?thread={thread}").status_code == 200
    assert engine_client.post("/api/v1/threads/TH-NOPE/resolve").status_code == 404


def test_installed_brain_opens_work_in_part_on_the_engine() -> None:
    """Live data on the engine: Work is partly built, its threads answer, the rest stay held."""
    config = replace(
        make_config(dev_identity=False, owner_login="owner@example.com"),
        engine="standin",
        data="live",
    )
    owner = {"Tailscale-User-Login": "owner@example.com"}
    with TestClient(create_app(config), headers=owner) as live:
        live.headers["X-CSRF-Token"] = live.get("/api/v1/session").json()["csrf_token"]
        areas = {a["path"]: a for a in live.get("/api/v1/build").json()["areas"]}
        assert areas["/work"]["status"] == "partial"
        assert "Threads" in areas["/work"]["note"]
        assert live.get("/api/v1/work").status_code == 200
        for method, path in (
            ("POST", "/ideas"),
            ("GET", "/work-items/WI-1"),
            ("POST", "/products/P-1/retire"),
            ("POST", "/proposals/PR-1/decision"),
        ):
            answer = live.request(method, f"/api/v1{path}", json={})
            assert answer.status_code == 404, path
            assert answer.json()["error"] == "not_built", path


def test_installed_brain_shows_only_real_sections_on_today_and_work() -> None:
    """Live data on the engine: Today opens in part, Work shows no fixture reviews (222)."""
    config = replace(
        make_config(dev_identity=False, owner_login="owner@example.com"),
        engine="standin",
        data="live",
    )
    owner = {"Tailscale-User-Login": "owner@example.com"}
    with TestClient(create_app(config), headers=owner) as live:
        live.headers["X-CSRF-Token"] = live.get("/api/v1/session").json()["csrf_token"]
        areas = {a["path"]: a for a in live.get("/api/v1/build").json()["areas"]}
        assert areas["/"]["status"] == "partial"
        assert areas["/models"]["status"] == "not_built"
        today = live.get("/api/v1/today").json()
        assert set(today["unbuilt"]) == {"agenda", "team", "health", "systems"}
        for key in ("agenda", "team", "tasks", "tiles", "metrics"):
            assert today[key] == [], key
        assert today["spend_label"] == ""
        assert today["setup"] is None
        board = live.get("/api/v1/work").json()
        assert board["reviews"] == [] and board["ideas"] == [] and board["products"] == []


def test_mock_engine_keeps_work_unbuilt_on_the_installed_brain() -> None:
    """Without the engine there are no real threads, so Work stays not built."""
    config = replace(make_config(dev_identity=False, owner_login="owner@example.com"), data="live")
    owner = {"Tailscale-User-Login": "owner@example.com"}
    with TestClient(create_app(config), headers=owner) as live:
        areas = {a["path"]: a for a in live.get("/api/v1/build").json()["areas"]}
        assert areas["/work"]["status"] == "not_built"
        assert live.get("/api/v1/work").status_code == 404


def test_installed_brain_opens_memory_and_search_on_the_engine() -> None:
    """Live data on the engine: a remembered message shows in Memory, a chat is found by Search."""
    config = replace(
        make_config(dev_identity=False, owner_login="owner@example.com"),
        engine="standin",
        data="live",
    )
    owner = {"Tailscale-User-Login": "owner@example.com"}
    with TestClient(create_app(config), headers=owner) as live:
        live.headers["X-CSRF-Token"] = live.get("/api/v1/session").json()["csrf_token"]
        areas = {a["path"]: a for a in live.get("/api/v1/build").json()["areas"]}
        assert (areas["/memory"]["status"], areas["/search"]["status"]) == ("built", "partial")
        assert live.get("/api/v1/memory").json()["items"] == []

        sent = live.post("/api/v1/chat/atlas", json={"text": "I like oolong tea"}).json()
        thread = sent["thread"]["id"]
        mine = settled(live, "atlas", thread)["messages"][0]
        assert (
            live.post(f"/api/v1/chat/atlas/{thread}/messages/{mine['id']}/remember").status_code
            == 200
        )
        (item,) = live.get("/api/v1/memory").json()["items"]
        assert (item["text"], item["how"], item["source_lead_id"]) == (
            "I like oolong tea",
            "said",
            "atlas",
        )
        forgotten = live.post(f"/api/v1/memory/{item['id']}/forget").json()
        assert [f["id"] for f in forgotten["forgotten"]] == [item["id"]]
        assert (
            live.post(f"/api/v1/memory/{item['id']}/restore").json()["items"][0]["id"] == item["id"]
        )

        section, notes = live.get("/api/v1/search", params={"q": "oolong"}).json()["sections"]
        assert section["name"] == "Past chats"
        # No vault service runs here: the page says so, and the past chats still show.
        assert notes == {"name": "Notes can't be searched right now", "results": []}
        assert [r["href"] for r in section["results"]] == [f"/chat?lead=atlas&thread={thread}"]
        assert (
            live.post("/api/v1/guide/ask", json={"question": "hi", "path": "/"}).status_code == 404
        )


def test_system_pool_comes_from_the_engine() -> None:
    """With the engine, System's pool is the arbiter's mode and the lock's resident models."""
    from aiplatform.pipeline_engine.standin import StandInOptions, build_standin
    from control_center.backends.engine.status import EngineStatus
    from control_center.backends.mock.world import build_world
    from control_center.events import EventBus

    pool = EngineStatus(
        build_world(EventBus(), live=True), build_standin(StandInOptions())
    ).pool_state()
    assert pool.mode == "L" and pool.label == "Mode L"
    assert pool.loaded == ["standin-converse", "standin-embed"]
    assert pool.options == [] and pool.can_end is False
