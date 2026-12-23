"""Made-up factory requests, for development and tests.

On the installed Brain this class is never real (it lives in the mock package), so the page that
uses it stays "Not built yet" until ``FileRequests`` replaces it.
"""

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
        """Start with no requests; the queue task adds the three."""
        self._requests: dict[str, RequestView] = {}

    def overview(self) -> RequestList:
        """The made-up requests, without their requirements."""
        rows = [
            RequestRow(id=r.id, title=r.title, state=r.state, note=r.note, updated=r.updated)
            for r in self._requests.values()
        ]
        return RequestList(available=True, problem="", requests=rows)

    def get(self, request_id: str) -> RequestView:
        """One made-up request."""
        raise NotImplementedError("written by queue task rq4-mock-requests")

    def approve(self, request_id: str, digest: str) -> None:
        """Move a waiting request on."""
        raise NotImplementedError("written by queue task rq4-mock-requests")

    def cancel(self, request_id: str) -> None:
        """Cancel a request."""
        raise NotImplementedError("written by queue task rq4-mock-requests")
