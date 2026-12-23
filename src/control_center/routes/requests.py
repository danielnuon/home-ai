"""Factory request routes (spec v2 §9.3): progress, the requirements, approve and cancel.

A request has the id of the idea it came from, or of the finding. The rules (what may be approved
or cancelled, and when) are in the backend, and the queue checks every decision again.
"""

from fastapi import APIRouter

from control_center.contract.requests import RequestApproval, RequestList, RequestView
from control_center.routes import BackendsDep

router = APIRouter()


@router.get("/requests")
def requests(backends: BackendsDep) -> RequestList:
    """Every request the queue last reported, the latest change first."""
    return backends.requests.overview()


@router.get("/requests/{request_id}")
def request(request_id: str, backends: BackendsDep) -> RequestView:
    """One request with its requirements and their digest; 404 when the queue reports none."""
    return backends.requests.get(request_id)


@router.post("/requests/{request_id}/approve", status_code=204)
def approve_request(request_id: str, body: RequestApproval, backends: BackendsDep) -> None:
    """Approve the requirements the Owner read; 409 when they changed or aren't waiting."""
    backends.requests.approve(request_id, body.digest)


@router.post("/requests/{request_id}/cancel", status_code=204)
def cancel_request(request_id: str, backends: BackendsDep) -> None:
    """Stop work on a request; 409 when it is already merged or cancelled."""
    backends.requests.cancel(request_id)
