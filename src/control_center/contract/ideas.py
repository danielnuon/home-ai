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


IdeaVerdict = Literal["exists", "partly", "none", "unsure"]
IdeaCovered = Literal["yes", "no", "silent"]


class IdeaPoint(ContractModel):
    """One thing found on the web, with the number of its source."""

    text: str
    source: int = Field(ge=1)


class IdeaNeed(ContractModel):
    """One thing the plan must do, and whether something found does it."""

    text: str
    covered: IdeaCovered
    """Silent when no page says."""
    source: int = Field(ge=0)
    """The number of the source, 0 when silent."""


class IdeaSource(ContractModel):
    """Where points came from. The page's title is left out: its author chose it."""

    number: int = Field(ge=1)
    site: str
    url: str


class IdeaCheckView(ContractModel):
    """What the web says about an idea, and what of the plan exists already.

    For the Owner's eyes only: none of it goes into the plan or the request.
    """

    verdict: IdeaVerdict
    needs: list[IdeaNeed]
    answer: str
    """The reader's last short answer."""
    points: list[IdeaPoint]
    sources: list[IdeaSource]
    searched: list[str]
    """What was sent to the search company."""
    ignored: int = Field(ge=0)
    """Pages left out because they tried to give orders."""
    earlier_plan: bool = False
    """Whether the plan has changed since the check."""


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
    check: IdeaCheckView | None = None
    """The last web check, when there is one."""


class IdeaRow(ContractModel):
    """One conversation in the list: enough to recognise it and see what it waits for."""

    id: str
    title: str
    """The first line of the idea with text in it, at most 80 characters."""
    state: IdeaState


class IdeaList(ContractModel):
    """The newest ``IDEAS_SHOWN`` conversations, newest first."""

    ideas: list[IdeaRow]
