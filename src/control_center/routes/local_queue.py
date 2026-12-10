"""Local agents (decision 230): what the Mac's local coding agents are doing. Read-only."""

from fastapi import APIRouter

from control_center.contract.local_queue import LocalQueueOverview
from control_center.routes import BackendsDep

router = APIRouter()


@router.get("/local-queue")
def local_queue(backends: BackendsDep) -> LocalQueueOverview:
    """Each task's state, the latest events and Claude's review lists, as last reported."""
    return backends.local_queue.overview()
