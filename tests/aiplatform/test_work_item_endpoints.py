"""Owner commands on work items through the engine (slice 11.2, decision 236)."""

import sqlite3
import threading
from datetime import UTC, datetime
from typing import Any

import pytest

from aiplatform.development.work_items import WorkItems
from aiplatform.pipeline_engine.endpoints import EndpointError
from aiplatform.pipeline_engine.work_item_endpoints import WorkItemOps


class Audit:
    """Collects audit events."""

    def __init__(self) -> None:
        """Start empty."""
        self.events: list[dict[str, Any]] = []

    def emit(self, event: dict[str, Any]) -> None:
        """Keep ``event``."""
        self.events.append(event)


@pytest.fixture
def ops() -> WorkItemOps:
    """Work-item ops over an in-memory tasks.db."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    lock = threading.RLock()
    items = WorkItems(conn, clock=lambda: datetime(2026, 12, 10, tzinfo=UTC), lock=lock)
    return WorkItemOps(items, lock, Audit())  # type: ignore[arg-type]


def test_new_direct_request_waits_at_d0_for_g1(ops: WorkItemOps) -> None:
    """A new item starts at D0 and cannot leave it without the gate's G1."""
    wid = ops.ops()["work.item.new"]({"product": "demo", "title": " Login ", "risk_class": "R1"})[
        "id"
    ]
    item = ops.items.get(wid)
    assert (item.current_stage, item.origin, item.title) == ("D0", "direct", "Login")
    assert not ops.items.implementation_allowed(wid)
    assert ops.audit.events[-1] == {  # type: ignore[attr-defined]
        "event": "owner_command", "command": "work_item.new", "work_item": wid,
    }  # fmt: skip


@pytest.mark.parametrize(
    "request_",
    [
        {"product": "Demo", "title": "x", "risk_class": "R1"},
        {"product": "demo--x", "title": "x", "risk_class": "R1"},
        {"product": "demo", "title": "  ", "risk_class": "R1"},
        {"product": "demo", "title": "x" * 201, "risk_class": "R1"},
        {"product": "demo", "title": "x", "risk_class": "R2"},
        {"product": "demo", "title": "x", "risk_class": "R3"},
    ],
)
def test_bad_new_requests_are_refused_and_write_nothing(
    ops: WorkItemOps, request_: dict[str, str]
) -> None:
    """Bad names, titles and classes (R2 before Phase 13, R3 ever) are refused."""
    with pytest.raises(EndpointError):
        ops.ops()["work.item.new"](request_)
    assert ops.items.conn.execute("SELECT count(*) FROM work_items").fetchone()[0] == 0


def test_pause_resume_cancel(ops: WorkItemOps) -> None:
    """Pause stops advancing, resume allows it, cancel is final and audited."""
    run = ops.ops()
    wid = run["work.item.new"]({"product": "demo", "title": "x", "risk_class": "R0"})["id"]
    run["work.item.pause"]({"id": wid})
    assert ops.items.get(wid).paused
    run["work.item.resume"]({"id": wid})
    assert not ops.items.get(wid).paused
    run["work.item.cancel"]({"id": wid})
    assert ops.items.get(wid).state == "cancelled"
    assert ops.items.stage_history(wid)[-1]["status"] == "returned"
    with pytest.raises(EndpointError):
        run["work.item.pause"]({"id": wid})
    with pytest.raises(EndpointError, match="isn't there"):
        run["work.item.cancel"]({"id": "WI-NOPE"})
    commands = [e["command"] for e in ops.audit.events]  # type: ignore[attr-defined]
    assert commands == ["work_item.new", "work_item.pause", "work_item.resume", "work_item.cancel"]
