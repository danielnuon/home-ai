"""Where the system build stands (decision 249), for Today's temporary System build widget."""

import json
from functools import cache
from importlib.resources import files

from fastapi import APIRouter

from control_center.backends.build_milestones import milestone_status
from control_center.contract.build_progress import BuildProgress
from control_center.contract.local_queue import LocalQueueOverview
from control_center.routes import BackendsDep

router = APIRouter()


@cache
def load_build_progress() -> BuildProgress:
    """The build progress file shipped with this release, checked against the contract."""
    text = files("control_center").joinpath("data", "build_progress.json").read_text("utf-8")
    return BuildProgress.model_validate(json.loads(text))


def live_progress(plan: BuildProgress, queue: LocalQueueOverview) -> BuildProgress:
    """Join the live queue state to the cached plan without mutating it.

    Returns plan unchanged when any guard condition is met: no roadmap,
    queue unavailable, a problem is set, the queue is stale, the update
    timestamp is missing, build counts are absent, or build tasks are
    empty.
    """
    from control_center.contract.build_progress import BuildMilestone

    if plan.roadmap is None:
        return plan

    available = queue.available
    problem = queue.problem
    stale = queue.stale
    updated = queue.updated
    build_counts = queue.build_counts
    build_tasks = queue.build_tasks

    if (
        not available
        or problem is not None
        or stale
        or updated is None
        or build_counts is None
        or not build_tasks
    ):
        return plan

    milestones = plan.roadmap.milestones
    new_milestones: list[BuildMilestone] = []
    any_activity = False

    for item in milestones:
        state, activity = milestone_status(item.tasks, build_tasks, item.state, item.finish)
        if activity:
            any_activity = True
            new_milestones.append(item.model_copy(update={"state": state, "activity": activity}))
        else:
            new_milestones.append(item)

    if not any_activity:
        return plan

    new_roadmap = plan.roadmap.model_copy(
        update={"milestones": new_milestones, "reported": updated}
    )
    return plan.model_copy(update={"roadmap": new_roadmap})


@router.get("/build-progress")
def build_progress(backends: BackendsDep) -> BuildProgress:
    """The build plan's phases with each one's state, the slice in focus and what is next."""
    return live_progress(load_build_progress(), backends.local_queue.overview())
