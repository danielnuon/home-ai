"""Areas, notes and Capture: Brain's view of the Markdown vault (spec v2 sections 7 and 8.1).

Brain is in no vault group. On the installed Brain every read and write here goes through the
``aivault`` service, which checks the class; until that service is built the pages stay
"Not built yet". Everything is read-only except Capture, which only ever adds a new note under
``<class>/captures/``.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import Field

from control_center.contract.base import ContractModel

VaultClass = Literal["public", "internal", "restricted"]
CaptureClass = Literal["public", "internal"]
"""Capture never writes restricted notes from Brain (they need the step-up, spec v2 7.1)."""

CAPTURE_MAX_CHARS = 10_000
TITLE_MAX_CHARS = 120


class VaultItem(ContractModel):
    """One line of a rollup: a note (or one checklist task in it, ``rel`` ending ``#L<n>``)."""

    rel: str
    cls: VaultClass
    title: str
    due: date | None
    detail: str
    area: str
    """The area slug; ``""`` for a note with no area."""


class AreaCard(ContractModel):
    """One card on the Areas page: counts from the area's rollup."""

    slug: str
    name: str
    cls: VaultClass
    open_projects: int
    overdue: int
    due_soon: int
    waiting: int
    obligations: int
    last_activity: datetime | None
    locked: bool = False
    """A restricted area shown by name only: its counts are 0 until the passkey opens it."""


class CaptureDestination(ContractModel):
    """A destination for captures: an area slug and name, with its class.

    The area need not contain a note.
    """

    slug: str
    name: str
    cls: CaptureClass


class AreasOverview(ContractModel):
    """Every area the vault has notes for, by name, and how many notes failed to parse."""

    areas: list[AreaCard]
    problems: int
    """Notes with bad front matter; they are left out of every rollup until fixed."""
    updated: datetime | None
    """When the rollups were last written; None before the first run."""
    destinations: list[CaptureDestination] = Field(default_factory=list)


class AreaDetail(ContractModel):
    """One area opened: its rollup lists."""

    slug: str
    name: str
    cls: VaultClass
    open_projects: list[VaultItem]
    overdue: list[VaultItem]
    due_soon: list[VaultItem]
    waiting: list[VaultItem]
    obligations: list[VaultItem]


class NoteView(ContractModel):
    """One note, read-only: Brain renders ``body`` with the safe Markdown renderer (PR 154)."""

    rel: str
    cls: VaultClass
    title: str
    front: dict[str, str]
    """The front matter as written (keys and text values)."""
    body: str
    editor_url: str | None
    """An "open in editor" link on the Mac, or None when none is set up."""


class VaultToday(ContractModel):
    """The vault section of Today: across every area Brain may show, at most 20 per list."""

    overdue: list[VaultItem]
    due_soon: list[VaultItem]
    waiting: list[VaultItem]


class CaptureRequest(ContractModel):
    """A quick note from the phone, filed later by a triage job."""

    area: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")
    cls: CaptureClass = "internal"
    title: str = Field(default="", max_length=TITLE_MAX_CHARS)
    text: str = Field(min_length=1, max_length=CAPTURE_MAX_CHARS)


class CaptureResult(ContractModel):
    """Where the capture was written."""

    rel: str
    cls: CaptureClass
