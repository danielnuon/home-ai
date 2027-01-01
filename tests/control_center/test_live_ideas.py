"""The idea chat as the installed Brain runs it: real sessions, outbox and vault service."""

import threading
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from aiplatform.inference.engine import Token
from aiplatform.inference.router import Payload, Request, Router
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from aiplatform.web_lookup.rounds import Rounds
from control_center import wiring
from control_center.backends.errors import ConflictError
from control_center.backends.ideas import SessionIdeas
from control_center.backends.live_ideas import live_ideas
from control_center.backends.media import LiveMedia
from control_center.backends.mock.ideas import MockIdeas
from control_center.backends.mock.media import MockMedia
from control_center.backends.outbox import Outbox
from control_center.backends.vault_client import AivaultVault
from tests.control_center.conftest import empty_vault_service

ASK = "1. A made-up question?"
FRAME = "PROBLEM: A made-up problem.\nASSUMPTION: a | TEST: b\nRECOMMENDATION: Try it."


class ScriptedRouter:
    """Answers each planner call with the next reply; `before` runs while a call is open."""

    def __init__(self, *replies: str, before: Callable[[], None] = lambda: None) -> None:
        """Keep the replies in order."""
        self.replies = list(replies)
        self.before = before
        self.roles: list[str] = []

    def route(self, request: Request, payload: Payload) -> list[Any]:
        """Stream one reply and say it finished."""
        self.roles.append(request.role)
        self.before()
        assert payload.on_token is not None
        payload.on_token(Token(self.replies.pop(0)), 0)
        return [SimpleNamespace(stop_reason="finished")]


def test_from_an_idea_to_a_request_the_queue_can_read(tmp_path: Path) -> None:
    """Start, frame, change and confirm leave two private notes and one request, and survive."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    router = ScriptedRouter(ASK, FRAME, FRAME.replace("Try it", "Try it small"))
    with empty_vault_service(tmp_path / "vault") as socket:
        ideas = live_ideas(
            cast(Router, router), AivaultVault(socket), tmp_path / "data", Outbox(folder).request
        )
        started = ideas.start("A made-up idea")
        assert started.state == "asking"
        framed = ideas.answer(started.id, "frame it")
        assert framed.state == "framed" and framed.note_rel == f"drafts/{started.id}.md"
        changed = ideas.revise(started.id, "Smaller, please.")
        assert "Try it small" in changed.framed
        assert changed.note_rel == f"drafts/{started.id}-2.md"
        assert list(folder.iterdir()) == []  # nothing leaves before the Owner confirms
        done = ideas.confirm(started.id)
    assert done.state == "confirmed"
    assert [p.name for p in folder.iterdir()] == [f"{started.id}.request.md"]
    assert "Try it small" in (folder / f"{started.id}.request.md").read_text()
    notes = class_dir(tmp_path / "vault", DataClass.INTERNAL) / "drafts"
    assert len(list(notes.glob("idea-*.md"))) == 2
    assert set(router.roles) == {"Spark"}
    again = live_ideas(
        cast(Router, router), AivaultVault(socket), tmp_path / "data", Outbox(folder).request
    )
    assert again.get(started.id).state == "confirmed"
    with pytest.raises(ConflictError):
        again.confirm(started.id)


def test_a_missing_outbox_keeps_the_idea_framed(tmp_path: Path) -> None:
    """Before the desk install makes the folder, confirming says so and can be tried again."""
    folder = tmp_path / "outbox"
    with empty_vault_service(tmp_path / "vault") as socket:
        ideas = live_ideas(
            cast(Router, ScriptedRouter(ASK, FRAME)),
            AivaultVault(socket),
            tmp_path / "data",
            Outbox(folder).request,
        )
        idea = ideas.start("A made-up idea").id
        ideas.frame(idea)
        with pytest.raises(ConflictError, match="couldn't reach the queue's folder"):
            ideas.confirm(idea)
        assert ideas.get(idea).state == "framed"
        folder.mkdir()
        assert ideas.confirm(idea).state == "confirmed"


def test_a_second_change_waits_its_turn(tmp_path: Path) -> None:
    """While the planner thinks, another change is refused, reading works, and nothing is lost."""
    thinking, go_on = threading.Event(), threading.Event()

    def before() -> None:
        thinking.set()
        assert go_on.wait(10)

    router = ScriptedRouter(ASK, "1. Another question?")
    saved: list[str] = []
    ideas = live_ideas(
        cast(Router, router),
        SimpleNamespace(save_idea=lambda name, _text: saved.append(name) or f"drafts/{name}"),
        tmp_path,
        lambda _item, _text: "x",
    )
    idea = ideas.start("A made-up idea").id
    router.before = before
    worker = threading.Thread(target=ideas.answer, args=(idea, "The first answer"))
    worker.start()
    try:
        assert thinking.wait(10)
        for change in (
            lambda: ideas.answer(idea, "again"),
            lambda: ideas.frame(idea),
            lambda: ideas.revise(idea, "x"),
            lambda: ideas.confirm(idea),
            lambda: ideas.start("Another"),
        ):
            with pytest.raises(ConflictError, match="still working"):
                change()
        assert len(ideas.get(idea).turns) == 1 and len(ideas.recent().ideas) == 1
    finally:
        go_on.set()
        worker.join(10)
    assert [t.text for t in ideas.get(idea).turns][1] == "The first answer"
    router.before = lambda: None
    router.replies.append(FRAME)
    assert ideas.frame(idea).state == "framed"  # the turn is free again


@pytest.mark.parametrize("live", [True, False])
def test_only_the_installed_local_engine_gets_the_real_chat(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, live: bool
) -> None:
    """Live data on the local engine gets it, with the vault and data folder it was given."""
    seen: list[tuple[Any, ...]] = []
    worker = SimpleNamespace(arbiter=SimpleNamespace(lock=None), token="made-up", port=9)
    router = SimpleNamespace(worker=worker)
    local = SimpleNamespace(router=router, endpoints=SimpleNamespace())
    monkeypatch.setattr(wiring, "build_local", lambda _options: local)
    monkeypatch.setattr(wiring, "model_label", lambda _lock: "Sample")
    for name in ("EngineLeadChat", "EngineStatus", "EngineWork", "EngineMaintenance"):
        monkeypatch.setattr(wiring, name, lambda *_args, **_kwargs: SimpleNamespace())
    monkeypatch.setattr(wiring, "EngineMemory", lambda *_args: SimpleNamespace())

    def build(*args: Any) -> SessionIdeas:
        seen.append(args)
        return live_ideas(*args)

    monkeypatch.setattr(wiring, "live_ideas", build)
    socket = tmp_path / "v.sock"
    backends, _ = wiring.build_mock_backends(
        engine="local", live=live, engine_dir=tmp_path, vault_socket=socket
    )
    if not live:
        assert isinstance(backends.ideas, MockIdeas) and seen == []
        assert isinstance(backends.media, MockMedia)
        return
    assert isinstance(backends.ideas, SessionIdeas)
    assert isinstance(backends.media, LiveMedia)
    assert (backends.media._client._token, backends.media._client._port) == ("made-up", 9)
    assert isinstance(backends.vault, AivaultVault) and backends.vault.path == socket
    ((got_router, got_vault, got_dir, got_request, got_rounds),) = seen
    assert (got_router, got_dir) == (router, tmp_path)
    assert isinstance(got_rounds, Rounds)
    assert got_vault is backends.vault
    assert got_request.__self__ is backends.requests._outbox  # type: ignore[attr-defined]
