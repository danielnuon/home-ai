"""The stand-in engine serves Brain's work-item operations (slice 11.2, decision 236)."""

import os
from pathlib import Path
from typing import Any

import pytest

from aiplatform.pipeline_engine.endpoints import Callers
from aiplatform.pipeline_engine.standin import StandInEngine, StandInOptions, build_standin

UID = os.getuid()


@pytest.fixture
def engine(tmp_path: Path) -> StandInEngine:
    """The stand-in engine on a tasks.db file; Brain is this test's user ID."""
    callers = Callers(brain=frozenset({UID}), adapter=frozenset({UID + 1}))
    return build_standin(StandInOptions(db_path=str(tmp_path / "tasks.db"), callers=callers))


def call(e: StandInEngine, op: str, uid: int = UID, **fields: Any) -> dict[str, Any]:
    """One request to the endpoints."""
    return e.endpoints.handle(uid, {"op": op} | fields)


def test_a_new_item_is_listed_waiting_at_d0(engine: StandInEngine) -> None:
    """work.item.new starts an item at D0; work.items and work.item show it."""
    assert call(engine, "work.items") == {"ok": True, "items": []}
    made = call(engine, "work.item.new", product="demo", title="Login", risk_class="R1")
    assert made["ok"] is True
    items = call(engine, "work.items")["items"]
    assert [(i["id"], i["stage"], i["state"]) for i in items] == [(made["id"], "D0", "active")]
    sheet = call(engine, "work.item", id=made["id"])["item"]
    assert sheet["implementation_allowed"] is False
    assert any(e["event"] == "owner_command" for e in engine.audit.events)


def test_pause_and_cancel_go_through_the_engine(engine: StandInEngine) -> None:
    """Owner commands change the stored item."""
    wid = call(engine, "work.item.new", product="demo", title="Login", risk_class="R0")["id"]
    call(engine, "work.item.pause", id=wid)
    assert call(engine, "work.item", id=wid)["item"]["paused"] is True
    call(engine, "work.item.cancel", id=wid)
    assert call(engine, "work.items")["items"] == []


def test_only_brain_may_call_work_item_ops(engine: StandInEngine) -> None:
    """The adapter's user is refused."""
    refused = call(engine, "work.item.new", uid=UID + 1, product="d", title="t", risk_class="R0")
    assert refused == {"ok": False, "error": "forbidden"}
    assert call(engine, "work.items", uid=UID + 1) == {"ok": False, "error": "forbidden"}


def test_brain_board_shows_engine_items(engine: StandInEngine) -> None:
    """EngineWork puts the engine's items on Work's board, as cards, with the WIP count."""
    from control_center.backends.engine.work import EngineWork
    from control_center.backends.mock.engine import MockPipelineEngine
    from control_center.backends.mock.world import build_world
    from control_center.events import EventBus

    wid = call(engine, "work.item.new", product="demo", title="Login", risk_class="R1")["id"]
    inner = MockPipelineEngine(build_world(EventBus(), live=False))
    board = EngineWork(inner, engine.endpoints).work_board()
    assert [(c.id, c.title, c.now, c.waiting_on_owner) for c in board.items] == [
        (wid, "Login", "D0 GOV-3", True)
    ]
    assert (board.wip.in_progress, board.wip.limit) == (0, 2)


def test_work_page_flags_what_is_not_built() -> None:
    """On the engine, Work is partial: item pages stay not built until their detail is mapped."""
    from pathlib import Path

    from control_center.build import derive
    from control_center.wiring import build_mock_backends

    backends, _ = build_mock_backends(None, "standin", live=True, engine_dir=Path("/nonexistent"))
    states = derive(backends)
    status, note = states.statuses["/work"]
    assert status == "partial"
    assert "item detail" in note
    held = {(r.method, r.template) for r in states.held}
    assert {("GET", "/work-items/{item_id}"), ("POST", "/ideas")} <= held
