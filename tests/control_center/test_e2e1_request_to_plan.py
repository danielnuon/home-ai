"""One request on both sides at once: Brain's files, the queue's folder and its report (e2e1).

Each part has its own tests. This one joins the real ones, so a name, a shape or a digest that
only one side changed shows up here. The planner's answers are made up; nothing runs a model.
"""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from control_center.backends.errors import ConflictError
from control_center.backends.outbox import Outbox
from control_center.backends.requests import EXPORT_NAME, FileRequests
from tests.aiplatform.test_work_plan import CODE, REQUIREMENTS, plan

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
