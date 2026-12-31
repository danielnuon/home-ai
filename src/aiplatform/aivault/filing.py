"""Filing a capture: the Owner's own move of one note from ``captures/`` to its place.

A capture starts as a plain note. Until it has the right type and date it shows in no rollup, so
Today and Areas never mention it. Filing rewrites four front matter keys and moves the note to
``notes/`` or ``projects/`` of the same class. The Owner's tap in Brain is the approval (spec v2
section 4.2), as it is for saving a capture: only Brain's user may ask, and no job or model tool
can. It can only move a note that sits directly in ``captures/``, never to another class, and it
never replaces a note. The move itself goes through ``changes.commit``, so it can be undone.

The vault service decides who may ask and for which classes. The docstrings and constants are the
contract (pinned in ``test_pivot_contracts.py``).
"""

import re
from datetime import date
from pathlib import Path

from aiplatform.aivault import changes
from aiplatform.aivault.changes import Edit
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout, notes

FILE_FOLDERS = {"note": "notes", "task": "notes", "project": "projects"}
"""What a capture can become, and the folder it goes to."""
FILE_KEYS = ("type", "area", "status", "due")
"""The front matter keys filing sets; every other line of the note stays as it is."""

_NOT_A_CAPTURE = "Only a quick note can be filed."
_UNREADABLE = "The note's front matter can't be read. Fix it in your editor first."


class FilingError(ValueError):
    """The capture can't be filed; the message is a fixed sentence that is safe to show."""


def _check_request(kind: str, due: str) -> None:
    """Refuse a kind or a due date that filing doesn't allow.

    Args:
        kind: What the capture should become.
        due: ``YYYY-MM-DD``, or ``""``.

    Raises:
        FilingError: The first three sentences in :func:`filed_text`.
    """
    if kind not in FILE_FOLDERS:
        raise FilingError("Pick note, task or project.")
    if not due:
        return
    if kind == "note":
        raise FilingError("A note has no due date; make it a task.")
    try:
        real = re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", due) and date.fromisoformat(due)
    except ValueError:
        real = None
    if not real:
        raise FilingError("The due date must be a real date.")


def _split(text: str) -> tuple[list[str], str]:
    """The front matter lines to keep, and the text that follows the new closing line."""
    lines = text.split("\n")
    if lines[0].rstrip(" ") != "---":
        return [], "\n" + text
    end = lines.index("---", 1)
    removed = tuple(f"{key}:" for key in FILE_KEYS)
    kept = [line for line in lines[1:end] if not line.startswith(removed)]
    return kept, "\n".join(lines[end + 1 :])


def filed_text(text: str, kind: str, area: str, due: str) -> str:
    r"""The note's text after filing.

    ``\r\n`` becomes ``\n``. The capture must read with ``notes.split_front_matter`` before
    anything is taken out, so a list under a removed key can't slide under another one.

    The new front matter is ``---``, then ``type: <kind>``, ``area: <area>``, ``status: active``
    (left out for a ``note``) and ``due: <due>`` (left out when ``due`` is ``""``), then the old
    front matter's lines in their order without those that start with one of :data:`FILE_KEYS`
    and a colon, then ``---``. The body follows unchanged. A capture without front matter gets a
    new block, a blank line and its whole text.

    The result must read back with ``notes.parse_note`` as exactly this type, area, status and
    due date, and be at most ``notes.MAX_NOTE_BYTES`` bytes of UTF-8.

    Args:
        text: The capture as it is on disk.
        kind: A key of :data:`FILE_FOLDERS`.
        area: The area's slug; the caller has checked that it belongs to the note's class.
        due: ``YYYY-MM-DD`` with ASCII digits (no other ISO form), or ``""`` for none.

    Returns:
        The new text.

    Raises:
        FilingError: "Pick note, task or project." for another kind; "A note has no due date; make
            it a task." for a ``due`` with kind ``note``; "The due date must be a real date." for
            a ``due`` that isn't one; "The note's front matter can't be read. Fix it in your
            editor first." for everything else.
    """
    _check_request(kind, due)
    text = text.replace("\r\n", "\n")
    status = None if kind == "note" else "active"
    head = ["---", f"type: {kind}", f"area: {area}"]
    head += ["status: active"] if status else []
    head += [f"due: {due}"] if due else []
    try:
        # Before anything is taken out: this refuses a list under a key that filing removes.
        notes.split_front_matter(text)
        old, rest = _split(text)
        result = "\n".join([*head, *old, "---", rest])
        note = notes.parse_note(result, rel="notes/x.md", cls=DataClass.INTERNAL)
        size = len(result.encode("utf-8"))
    except (notes.NoteError, UnicodeEncodeError):
        raise FilingError(_UNREADABLE) from None
    got = (note.type, note.area, note.status, note.due.isoformat() if note.due else "")
    if got != (kind, area, status, due) or size > notes.MAX_NOTE_BYTES:
        raise FilingError(_UNREADABLE)
    return result


def filing_edits(  # noqa: PLR0913, PLR0917 -- one move, all of it checked
    root: Path, cls: DataClass, rel: str, kind: str, area: str, due: str
) -> tuple[Edit, Edit]:
    """The two edits that move one capture to its place; nothing is written here.

    ``layout.parts(rel, cls)`` must give exactly two names: ``captures`` and one ending in
    ``.md``. The note is read with ``changes.read_note``. The first edit is the new note, under the
    same file name in the folder :data:`FILE_FOLDERS` names, with the text from
    :func:`filed_text`; the second removes the capture. ``changes.commit`` makes them, never over
    another note.

    Args:
        root: The vault root.
        cls: The capture's class; the note stays in it.
        rel: The capture, for example ``captures/2026-01-02-gutter-a1b2c3.md``.
        kind: A key of :data:`FILE_FOLDERS`.
        area: The area's slug, already checked against the class.
        due: ``YYYY-MM-DD``, or ``""``.

    Returns:
        The new note, then the removed capture.

    Raises:
        FilingError: From :func:`filed_text`; "Only a quick note can be filed." for any other or
            unsafe path; "That note can't be read." when ``changes.read_note`` refuses it.
        FileNotFoundError: No such capture.
        OSError: The capture can't be read.
    """  # noqa: DOC502, DOC503 reading the note raises the OSError
    try:
        folder, name = layout.parts(rel, cls)
    except ValueError:  # an unsafe path, or more or fewer than two names
        raise FilingError(_NOT_A_CAPTURE) from None
    if folder != "captures" or not name.endswith(layout.NOTE_SUFFIX):
        raise FilingError(_NOT_A_CAPTURE)
    try:
        text = changes.read_note(root, cls, rel)
    except changes.ChangeError:
        raise FilingError("That note can't be read.") from None
    if text is None:
        raise FileNotFoundError
    filed = filed_text(text, kind, area, due)
    return Edit(f"{FILE_FOLDERS[kind]}/{name}", None, filed), Edit(rel, text, None)
