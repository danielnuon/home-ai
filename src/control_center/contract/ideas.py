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
IDEAS_SHOWN = 50
"""How many conversations the list holds, newest first."""
IdeaState = Literal["asking", "framed", "confirmed"]
IdeaRole = Literal["owner", "planner"]


class IdeaText(ContractModel):
    """The Owner's idea, an answer to the planner, or a change to a framed idea.

    ``frame it`` as an answer frames at once.
    """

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


class IdeaRow(ContractModel):
    """One conversation in the list: enough to recognise it and see what it waits for."""

    id: str
    title: str
    """The first line of the idea with text in it, at most 80 characters."""
    state: IdeaState


class IdeaList(ContractModel):
    """The newest ``IDEAS_SHOWN`` conversations, newest first."""

    ideas: list[IdeaRow]
