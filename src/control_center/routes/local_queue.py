"""Local agents (decision 230): what the Mac's local coding agents are doing. Read-only."""

from fastapi import APIRouter, HTTPException

from control_center.contract.local_queue import LocalQueueOverview, QueueDecisions, QueueRun
from control_center.routes import BackendsDep

router = APIRouter()


@router.get("/local-queue")
def local_queue(backends: BackendsDep) -> LocalQueueOverview:
    """Each task's state, the latest events and Claude's review lists, as last reported."""
    return backends.local_queue.overview()


@router.get("/local-queue/runs/{task_id}/{attempt}")
def local_queue_run(task_id: str, attempt: int, backends: BackendsDep) -> QueueRun:
    """One attempt's step timeline (decision 257); 404 when it was never exported or is gone."""
    run = backends.local_queue.run(task_id, attempt)
    if run is None:
        raise HTTPException(status_code=404, detail="No timeline for this attempt.")
    return run


@router.get("/local-queue/decisions")
def local_queue_decisions(backends: BackendsDep) -> QueueDecisions:
    """The agents' stated reasons from recent job timelines, newest first (decision 258)."""
    return backends.local_queue.decisions()
