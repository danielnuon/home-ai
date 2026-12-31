"""One request on both sides at once: Brain's files, the queue's folder and its report (e2e1).

Each part has its own tests. This one joins the real ones, so a name, a shape or a digest that
only one side changed shows up here. The planner's answers are made up; nothing runs a model.
"""

import sys
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from aiplatform.inference.router import Router
from control_center import app
from control_center.backends.errors import ConflictError
from control_center.backends.live_ideas import live_ideas
from control_center.backends.outbox import Outbox
from control_center.backends.requests import EXPORT_NAME, FileRequests
from control_center.backends.vault_client import AivaultVault
from tests.aiplatform.test_work_plan import CODE, REQUIREMENTS, plan
from tests.control_center.conftest import empty_vault_service, make_config
from tests.control_center.test_live_ideas import ASK, FRAME, ScriptedRouter

ITEM = "idea-1"


class Both:
    """Brain and the queue, joined only by the outbox and the export folder."""

    def __init__(self, folder: Path) -> None:
        """Make the two shared folders and a side for each."""
        outbox, export = folder / "outbox", folder / "export"
        outbox.mkdir()
        export.mkdir()
        self.queue: Any = tq.Queue(folder / "q", export)
        self.queue.outbox_dir = outbox
        self.outbox = Outbox(outbox)
        self.brain = FileRequests(export / EXPORT_NAME, self.outbox)

    def queue_pass(self) -> None:
        """What the queue does between two tasks: collect, step, report."""
        tq._collect_decisions(self.queue)
        tq.step_items(self.queue)
        self.queue.write_status()

    def planner_answers(self, step: str, answer: Any) -> None:
        """The planner's job for this step ends with a checked answer."""
        task = self.queue.load(f"{ITEM}-{'req' if step == 'requirements' else 'plan'}")
        self.queue.finish(task, {"ok": True, "note": "written", "answer": answer})

    def tasks(self) -> list[str]:
        """The item's tasks in the queue, in order."""
        return sorted(task["id"] for task in self.queue.tasks())


@pytest.fixture
def both(tmp_path: Path) -> Both:
    """A request the Owner confirmed, with requirements that wait for them."""
    both = Both(tmp_path)
    both.outbox.request(ITEM, "Count the open notes")
    both.queue_pass()
    both.planner_answers("requirements", REQUIREMENTS)
    both.queue_pass()
    return both


def test_from_request_to_queued_tasks(both: Both) -> None:
    """The approval of what was on screen starts the plan, and the plan starts the tasks."""
    shown = both.brain.get(ITEM)
    assert shown.state == "wait_owner"
    assert shown.requirements.startswith("# Count open notes\n")
    assert both.tasks() == [f"{ITEM}-req"]
    both.brain.approve(ITEM, shown.digest)
    both.queue_pass()
    assert both.brain.get(ITEM).state == "planning"
    assert both.tasks() == [f"{ITEM}-plan", f"{ITEM}-req"]
    both.planner_answers("plan", {"version": 1, "slices": plan(CODE)})
    both.queue_pass()
    assert both.brain.get(ITEM).state == "building"
    assert len(both.tasks()) > 2  # the slices' own tasks


def test_nothing_starts_without_the_approval(both: Both) -> None:
    """More passes change nothing while the Owner hasn't answered."""
    both.queue_pass()
    both.queue_pass()
    assert both.brain.get(ITEM).state == "wait_owner"
    assert both.tasks() == [f"{ITEM}-req"]


def test_an_approval_of_older_requirements_starts_nothing(both: Both) -> None:
    """Brain refuses it, and so does the queue when the text changes on the way."""
    old = both.brain.get(ITEM).digest
    both.brain.approve(ITEM, old)
    folder = both.queue.root / "work" / ITEM
    tq.work_items.store_answer(folder, "requirements", REQUIREMENTS | {"title": "Count all"})
    both.queue_pass()
    assert both.brain.get(ITEM).state == "wait_owner"
    assert both.tasks() == [f"{ITEM}-req"]
    with pytest.raises(ConflictError, match="requirements changed"):
        both.brain.approve(ITEM, old)
    both.brain.approve(ITEM, both.brain.get(ITEM).digest)
    both.queue_pass()
    assert both.brain.get(ITEM).state == "planning"


def test_a_cancel_stops_it(both: Both) -> None:
    """No task is left to run, and Brain shows it as cancelled."""
    both.brain.approve(ITEM, both.brain.get(ITEM).digest)
    both.queue_pass()
    both.brain.cancel(ITEM)
    both.queue_pass()
    assert both.brain.get(ITEM).state == "cancelled"
    assert both.queue.load(f"{ITEM}-plan")["state"] == "cancelled"
    with pytest.raises(ConflictError, match="already finished"):
        both.brain.cancel(ITEM)


@pytest.fixture
def owner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, Both]]:
    """The Owner in the installed Brain, on live data with a scripted planner, and its queue."""
    both = Both(tmp_path)
    build_backends = app.build_mock_backends
    with empty_vault_service(tmp_path / "vault") as socket:
        router = cast(Router, ScriptedRouter(ASK, FRAME))
        chat = live_ideas(router, AivaultVault(socket), tmp_path / "data", both.outbox.request)

        def backends(*args: Any, **options: Any) -> Any:
            made, world = build_backends(*args, **options)
            return replace(made, ideas=chat, requests=both.brain), world

        monkeypatch.setattr(app, "build_mock_backends", backends)
        login = {"Tailscale-User-Login": "owner@example.com"}
        config = make_config(dev_identity=False, owner_login="owner@example.com")
        with TestClient(app.create_app(replace(config, data="live")), headers=login) as client:
            yield client, both


def test_the_installed_page_goes_from_an_idea_to_a_plan(owner: tuple[TestClient, Both]) -> None:
    """The page is open on live data, and its own routes carry an idea to an approved request."""
    client, both = owner
    assert client.post("/api/v1/idea-chats", json={"text": "An idea"}).status_code == 403
    client.headers["X-CSRF-Token"] = client.get("/api/v1/session").json()["csrf_token"]
    idea = client.post("/api/v1/idea-chats", json={"text": "An idea"}).json()["id"]
    assert client.post(f"/api/v1/idea-chats/{idea}/frame").json()["state"] == "framed"
    assert client.post(f"/api/v1/idea-chats/{idea}/confirm").json()["state"] == "confirmed"
    both.queue_pass()
    task = both.queue.load(f"{idea}-req")
    both.queue.finish(task, {"ok": True, "note": "written", "answer": REQUIREMENTS})
    both.queue_pass()
    shown = client.get(f"/api/v1/requests/{idea}").json()
    assert shown["state"] == "wait_owner"
    answer = client.post(f"/api/v1/requests/{idea}/approve", json={"digest": shown["digest"]})
    assert answer.status_code == 204
    both.queue_pass()
    assert client.get(f"/api/v1/requests/{idea}").json()["state"] == "planning"
