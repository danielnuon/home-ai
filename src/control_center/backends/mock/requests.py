"""Made-up factory requests, for development and tests.

On the installed Brain this class is never real (it lives in the mock package), so the page that
uses it stays "Not built yet" until ``FileRequests`` replaces it.
"""

import datetime as dt
import hashlib

from control_center.backends.errors import ConflictError, NotFoundError
from control_center.contract.requests import RequestList, RequestRow, RequestView

MOCK_REQUIREMENTS = (
    "# Reading list\n\n## Problem\n- Books to read are scattered over several notes.\n\n"
    "## Done when\n1. Given a new title, when it is saved, then it shows at the top of the list\n"
)
"""The requirements of every made-up request that has any."""


class MockRequests:
    """Three in-memory requests that follow the rules of ``FileRequests``.

    ``idea-mock-a`` is ``wait_owner`` with the note "read the requirements", ``idea-mock-b`` is
    ``building`` with the note "2 of 3 tasks done" and ``idea-mock-c`` is ``merged`` with a blank
    note. All hold :data:`MOCK_REQUIREMENTS`, its real SHA-256 as ``digest`` and the title
    "Reading list". ``updated`` is 2026-01-02 12:00, 11:00 and 10:00 UTC, so the list is in that
    order, and no action changes it.

    ``approve`` and ``cancel`` make the checks of ``FileRequests`` and raise its errors with the
    same words. ``approve`` then sets the state to ``planning`` with the note "splitting the
    work"; ``cancel`` sets it to ``cancelled`` with a blank note.
    """

    def __init__(self) -> None:
        """Start with the three made-up requests."""
        waiting = RequestView(
            id="idea-mock-a",
            title="Reading list",
            state="wait_owner",
            note="read the requirements",
            updated=dt.datetime(2026, 1, 2, 12, tzinfo=dt.UTC),
            requirements=MOCK_REQUIREMENTS,
            digest=hashlib.sha256(MOCK_REQUIREMENTS.encode()).hexdigest(),
        )
        building = waiting.model_copy(
            update={
                "id": "idea-mock-b",
                "state": "building",
                "note": "2 of 3 tasks done",
                "updated": dt.datetime(2026, 1, 2, 11, tzinfo=dt.UTC),
            }
        )
        merged = waiting.model_copy(
            update={
                "id": "idea-mock-c",
                "state": "merged",
                "note": "",
                "updated": dt.datetime(2026, 1, 2, 10, tzinfo=dt.UTC),
            }
        )
        self._requests = {r.id: r for r in (waiting, building, merged)}

    def overview(self) -> RequestList:
        """The made-up requests, without their requirements."""
        rows = [
            RequestRow(id=r.id, title=r.title, state=r.state, note=r.note, updated=r.updated)
            for r in self._requests.values()
        ]
        return RequestList(available=True, problem="", requests=rows)

    def get(self, request_id: str) -> RequestView:
        """One made-up request."""
        if request_id not in self._requests:
            raise NotFoundError("No such request.")
        return self._requests[request_id]

    def approve(self, request_id: str, digest: str) -> None:
        """Move a waiting request on."""
        request = self.get(request_id)
        if request.state != "wait_owner":
            raise ConflictError("This request isn't waiting for your approval.")
        if digest != request.digest:
            raise ConflictError("The requirements changed. Read them again.")
        self._requests[request_id] = request.model_copy(
            update={"state": "planning", "note": "splitting the work"}
        )

    def cancel(self, request_id: str) -> None:
        """Cancel a request."""
        request = self.get(request_id)
        if request.state in {"merged", "cancelled"}:
            raise ConflictError("This request is already finished.")
        self._requests[request_id] = request.model_copy(update={"state": "cancelled", "note": ""})
