"""Areas, notes and Capture: Brain's view of the Markdown vault (spec v2 sections 7 and 8.1).

Brain is in no vault group. On the installed Brain every read and write here goes through the
``aivault`` service, which checks the class; until that service is built the pages stay
"Not built yet". Everything is read-only except Capture, which only ever adds a new note under
``<class>/captures/``.
"""

from datetime import date, datetime
from typing import Annotated, Literal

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


class NoteHit(ContractModel):
    """One hit: public and internal notes only, best match first in each class."""

    rel: str
    cls: VaultClass
    title: str
    snippet: str


class NoteHits(ContractModel):
    """A search result: public and internal notes only, best match first in each class."""

    hits: list[NoteHit]


RecentFolder = Literal["captures", "drafts"]


class RecentNote(ContractModel):
    """One note in the captures or drafts folder; public and internal only."""

    rel: str
    cls: VaultClass
    title: str
    area: str
    """The area slug; ``""`` for a note with no area."""
    written: datetime


class RecentNotes(ContractModel):
    """The newest captures or drafts, newest first, at most 30, public and internal only."""

    notes: list[RecentNote]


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


FileKind = Literal["note", "task", "project"]
"""What a capture can become when it is filed."""


class FileCaptureRequest(ContractModel):
    """The Owner's own choice of where one capture goes; the note stays in its class."""

    cls: CaptureClass = "internal"
    rel: str = Field(min_length=1, max_length=1024)
    """The capture's path, directly under ``captures/``."""
    kind: FileKind
    area: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")
    due: date | None = None
    """For a task or a project."""


class FileCaptureResult(ContractModel):
    """Where the note is now, and the recorded change that undo takes back."""

    rel: str
    cls: CaptureClass
    change: str


ChangeId = Annotated[str, Field(pattern=r"^chg-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$")]


class ChangedNote(ContractModel):
    """What one recorded change did to one note; never the note's text."""

    rel: str
    change: Literal["added", "changed", "removed"]


class VaultChange(ContractModel):
    """One recorded change to the notes, which the Owner can take back."""

    id: ChangeId
    at: datetime
    actor: Literal["owner", "atlas", "job"]
    kind: Literal["capture", "draft", "note", "file", "edit", "undo"]
    cls: CaptureClass
    state: Literal["started", "done", "undone"]
    """``started``: cut off part way; undo puts back whatever was changed."""
    action: str
    """The approved action's id, or empty."""
    undoes: str
    """The change this one took back, or empty."""
    notes: list[ChangedNote]


class VaultChanges(ContractModel):
    """The newest changes to public and internal notes, newest first, at most 50."""

    changes: list[VaultChange]


class UndoResult(ContractModel):
    """What undo did, itself a change that can be undone."""

    change: ChangeId
    cls: VaultClass
    notes: list[ChangedNote]


class NoteVersions(ContractModel):
    """One note of a change: its text before and after the change, and now (None: no such note)."""

    rel: str
    change: Literal["added", "changed", "removed"]
    before: str | None
    after: str | None
    current: str | None
    edited: bool
    """The note was edited, moved or can't be read since the change, so undo would be refused."""


class VaultChangeDetail(ContractModel):
    """One recorded change with its notes' text; a restricted one only after a passkey step-up."""

    id: ChangeId
    at: datetime
    actor: Literal["owner", "atlas", "job"]
    kind: Literal["capture", "draft", "note", "file", "edit", "undo"]
    cls: VaultClass
    state: Literal["started", "done", "undone"]
    action: str
    undoes: str
    notes: list[NoteVersions]


SuggestionId = Annotated[str, Field(pattern=r"^sug-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$")]


class NoteLines(ContractModel):
    """One note of a change as the lines that go and the lines that come."""

    rel: str
    note: str
    """The note's title."""
    change: Literal["added", "changed", "moved", "removed"]
    came_from: str
    """A moved note's old path, or empty."""
    removed: list[str]
    added: list[str]


class AtlasSuggestion(ContractModel):
    """One change Atlas proposes. Nothing happens until the Owner approves it."""

    id: SuggestionId
    at: datetime
    kind: Literal["note.create", "note.edit", "note.file", "note.done"]
    cls: CaptureClass
    title: str
    why: str
    """Written by the model: shown as plain text, never as Markdown or links."""
    state: Literal["open", "asked"]
    """``asked``: approved a moment ago; the change is made within about 15 seconds."""
    problem: str
    """Why the last try changed nothing, or empty."""
    area: str
    """The area's name, or empty."""
    notes: list[NoteLines]


class AtlasSuggestions(ContractModel):
    """What waits for the Owner, newest first."""

    suggestions: list[AtlasSuggestion]
    paused: bool


class DismissSuggestion(ContractModel):
    """Not now (a week), or don't suggest this for this note again until it changes."""

    answer: Literal["later", "never"]


class PauseAtlas(ContractModel):
    """Whether Atlas has stopped looking for suggestions."""

    paused: bool


class AtlasChange(ContractModel):
    """One change Atlas made with the Owner's approval."""

    id: SuggestionId
    change: ChangeId
    """The recorded change; undo it with ``/vault-changes/{change}/undo``."""
    at: datetime
    cls: CaptureClass
    title: str
    area: str
    state: Literal["done", "undone"]
    edited: bool
    """The note was edited since, so undo would be refused."""
    blocked_by: str
    """The title of a later Atlas change to the same note that must be undone first, or empty."""
    redo: str
    """For an undone change, the undo's own id: undoing that puts the change back. Or empty."""
    notes: list[NoteLines]


class AtlasChanges(ContractModel):
    """What Atlas did, newest first, at most 100."""

    changes: list[AtlasChange]


class JobNote(ContractModel):
    """One note a job reads."""

    cls: CaptureClass
    rel: str = Field(min_length=1, max_length=1024)


class JobStart(ContractModel):
    """A draft, triage or summary job to start on the local model.

    ``title`` and ``instructions`` are not used for a triage: Brain words that one itself.
    """

    kind: Literal["draft", "triage", "summarize"]
    title: str = Field(default="", max_length=TITLE_MAX_CHARS)
    instructions: str = Field(default="", max_length=4_000)
    notes: list[JobNote] = Field(default_factory=list, max_length=20)


class JobStarted(ContractModel):
    """The job was handed to the queue; its draft shows on the Quick notes page when it is done."""

    id: str
