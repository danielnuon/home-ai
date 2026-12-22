"""Idea chat: a loose idea, the planner's questions, the framed idea, then a factory request.

Spec v2 §14 (first iteration). Brain shows one conversation per idea; the state machine lives in
``aiplatform.jobs.idea_sessions``. Nothing here starts work: confirming only writes the request
the factory's planner picks up.
"""

from typing import Literal

from pydantic import Field

from control_center.contract.base import ContractModel

IDEA_MAX_CHARS = 4000
"""Longest idea or answer Brain accepts in one message."""
IdeaState = Literal["asking", "framed", "confirmed"]
IdeaRole = Literal["owner", "planner"]


class IdeaText(ContractModel):
    """The Owner's idea, or an answer to the planner (``frame it`` frames at once)."""

    text: str = Field(min_length=1, max_length=IDEA_MAX_CHARS)


class IdeaTurnView(ContractModel):
    """One turn after the idea."""

    role: IdeaRole
    text: str


class IdeaView(ContractModel):
    """One idea conversation as Brain shows it."""

    id: str
    idea: str
    state: IdeaState
    turns: list[IdeaTurnView]
    rounds_left: int = Field(ge=0)
    framed: str = ""
    note_rel: str = ""
    request_rel: str = ""
