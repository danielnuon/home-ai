"""Build work Atlas proposes in chat, and the Owner's say on it (spec v2 section 19.3).

Atlas can only put a card in the chat. Send hands exactly the shown text to the local queue; the
digest binds the tap to it.
"""

from datetime import datetime
from typing import Literal

from pydantic import Field

from control_center.contract.base import ContractModel


class BuildOrderCard(ContractModel):
    """One card under one of Atlas's replies."""

    id: str
    kind: Literal["new", "stop"]
    title: str
    text: str
    """The whole request, or why to stop. Shown as plain text, never as Markdown or HTML."""
    item: str
    """The factory request it became, or the one it stops; its progress is at ``/requests``."""
    message_id: str
    """The reply the card belongs to."""
    outside: bool
    """This chat had read web pages or mail before Atlas wrote it, so the card says so."""
    state: Literal["open", "sent", "dismissed", "lapsed"]
    created: datetime
    digest: str


class BuildOrderList(ContractModel):
    """The cards of one chat, oldest first."""

    orders: list[BuildOrderCard]


class BuildOrderSend(ContractModel):
    """The Owner sends exactly the card with this digest."""

    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
