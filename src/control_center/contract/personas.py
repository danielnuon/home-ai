"""Personas: who each persona is and what it may touch (spec v2 sections 6 and 8.1, decision 258).

Read-only. Brain reads the persona files of the installed release; a persona changes only by
editing its file at the desk. A file the loader refuses is listed with its reason, never shown
half-parsed.
"""

from typing import Literal

from control_center.contract.base import ContractModel

PersonaClass = Literal["public", "internal", "restricted"]


class PersonaCard(ContractModel):
    """One persona as the loader checked it."""

    id: str
    name: str
    profile: str
    """The permission profile it narrows (spec v1 10.4)."""
    class_max: PersonaClass
    """The highest data class its jobs may read."""
    model_family: str
    burst: bool
    """May use the free-model burst lane (public jobs only, spec v2 4.4.1)."""
    context_cap: int | None
    grants: list[str]
    """The tools the tool server lets it call, sorted."""


class UnreadablePersona(ContractModel):
    """A persona file the loader refused."""

    file: str
    reason: str


class PersonasOverview(ContractModel):
    """Every persona file, sorted by id."""

    personas: list[PersonaCard]
    unreadable: list[UnreadablePersona]


class PersonaDetail(PersonaCard):
    """One persona with its prompt (plain text; the page shows it as Markdown)."""

    prompt: str
