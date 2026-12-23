"""Factory requests: what became of a confirmed idea, and the Owner's say on its requirements.

The local queue plans and builds each request (spec v2 §9.3) and exports what Brain may show as
``work.json``. Brain only reads that file; an approval or a cancel goes back through the outbox.
"""

from datetime import datetime
from typing import Literal

from pydantic import Field

from control_center.contract.base import ContractModel

RequestState = Literal[
    "planning", "wait_owner", "building", "review", "merged", "parked", "cancelled"
]
"""Where a request stands. ``merged`` means on the main branch, not installed on the Mac."""


class RequestRow(ContractModel):
    """One request in the list."""

    id: str
    title: str
    """The requirements' heading, or blank while there are none to read."""
    state: RequestState
    note: str
    """The queue's own few words on why it is in this state."""
    updated: datetime | None


class RequestList(ContractModel):
    """The requests as of the queue's last report, the latest change first."""

    available: bool
    problem: str
    """Why there is nothing to show, in plain words; blank when ``available``."""
    requests: list[RequestRow]


class RequestView(RequestRow):
    """One request with the text the Owner approves."""

    requirements: str
    """Markdown from a model: shown through the safe renderer, never as HTML."""
    digest: str
    """The SHA-256 of ``requirements``, sent back to approve it; blank when it can't be approved."""


class RequestApproval(ContractModel):
    """The Owner approves exactly the requirements with this digest.

    Approved requirements end up in the public repository, so the page says so beside the button.
    """

    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
