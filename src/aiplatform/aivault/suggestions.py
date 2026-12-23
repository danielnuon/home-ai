"""The suggestion store: what Atlas proposes, until the Owner answers (spec v2 section 15.2).

A suggestion is one exact change to one or two notes, a short title and one sentence of why. It
changes nothing. It lives in ``_system/suggestions/``, one JSON file each, which only aivault can
open (mode 0o700). Once it is applied the change journal (``changes.py``) holds the text, so the
record keeps only its titles.

Nothing here checks who asks: ``suggest_desk.py`` and the service do. Queue task ag1 writes the
bodies; the docstrings and constants are the contract (pinned in ``test_pivot_contracts.py``).
"""

from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from aiplatform.aivault.changes import Edit
from aiplatform.tool_server.identity import DataClass

FOLDER = "suggestions"
"""The records' folder inside ``_system``."""
VERSION = 1
SUGGESTION_ID = r"sug-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}"
"""An id, matched with ``re.fullmatch``; ids sort by time (UTC). It is also the ``action`` of the
change it becomes, so it must match ``changes.ACTION_ID`` too. The file is ``<id>.json``."""
KINDS = ("note.create", "note.edit", "note.file", "note.done")
"""What Atlas may suggest. Each one becomes a journal change, which can be undone; there is no
delete. A kind without an undo must never be added."""
STATES = ("open", "asked", "done", "later", "never", "dropped")
"""``open``: waits for the Owner. ``asked``: the Owner tapped Approve and the gate holds it.
``done``: the change was made. ``later``: Not now. ``never``: don't suggest this. ``dropped``: the
note changed or the suggestion got too old."""
WHY_MAX = 240
MAX_RECORD_BYTES = 400_000


class SuggestionError(ValueError):
    """The suggestion can't be used; the message is a fixed sentence that is safe to show."""


@dataclass(frozen=True)
class Suggestion:
    """One proposed change and what became of it."""

    id: str
    at: str
    """When it was made, as ``YYYY-MM-DDTHH:MM:SS+00:00``."""
    cls: DataClass
    kind: str
    rel: str
    """The note it is about; for ``note.create``, the note that led to it."""
    digest: str
    """SHA-256 (hex) of that note's text when the suggestion was made."""
    title: str
    """What it would do, such as ``Mark “Order air filters” done``."""
    did: str
    """The same once done, such as ``Marked “Order air filters” done``."""
    why: str
    """Atlas's sentence; the model wrote it, so it is only ever shown as plain text."""
    edits: tuple[Edit, ...]
    """The exact change; empty once the state is ``done``."""
    state: str = "open"
    moved: str = ""
    """When the state last changed, written like ``at``; ``""`` while it never has."""
    approval: str = ""
    """The gate's approval id while ``asked``."""
    change: str = ""
    """The journal's change id once ``done``."""
    problem: str = ""
    """A fixed sentence about the last failed try, or ``""``."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def save(root: Path, suggestion: Suggestion) -> None:
    """Write a record whole or not at all, replacing its earlier state.

    The folder is made with mode 0o700 when missing; a symbolic link there is refused. The JSON
    object has ``version``, every field of :class:`Suggestion` by name, ``cls`` as the lower-case
    class name and ``edits`` as a list of objects with ``rel``, ``before`` and ``after``. It goes
    to ``.<id>.tmp`` with mode 0o600, is synced, renamed to ``<id>.json``, and the folder is
    synced. A failure removes the temporary file.

    Args:
        root: The vault root.
        suggestion: The suggestion.

    Raises:
        SuggestionError: "The suggestion couldn't be saved." for any ``OSError``, a link, an id
            that is not a full match of :data:`SUGGESTION_ID`, or more than
            :data:`MAX_RECORD_BYTES` bytes, ``from None``.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = root, suggestion
    _not_written("ag1-suggestion-store")


def load(root: Path, suggestion_id: str) -> Suggestion:
    """One record, checked: the version, every field's type, and values from the constants above.

    Only a regular file with one name, opened without following a link, and at most
    :data:`MAX_RECORD_BYTES` bytes is read. The record's ``id`` must be the file's.

    Args:
        root: The vault root.
        suggestion_id: The id; anything but a full match of :data:`SUGGESTION_ID` is "gone".

    Returns:
        The suggestion.

    Raises:
        SuggestionError: "That suggestion is gone." or "That suggestion can't be read.",
            ``from None``.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = root, suggestion_id
    _not_written("ag1-suggestion-store")


def every(root: Path) -> list[Suggestion]:
    """Every record that can be read, newest first. Others are left out; no folder gives ``[]``.

    Args:
        root: The vault root.

    Returns:
        The suggestions, note text included: the caller must not log it.
    """
    _ = root
    _not_written("ag1-suggestion-store")


def remove(root: Path, suggestion_id: str) -> None:
    """Delete one record. A record that is already gone is fine.

    Args:
        root: The vault root.
        suggestion_id: The id.

    Raises:
        SuggestionError: "That suggestion is gone." for an id that is not a full match of
            :data:`SUGGESTION_ID`; "The suggestion couldn't be removed." for any other
            ``OSError``, ``from None``.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = root, suggestion_id
    _not_written("ag1-suggestion-store")
