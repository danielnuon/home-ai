"""Filing a capture: the Owner's own move of one note from ``captures/`` to its place.

A capture starts as a plain note. Until it has the right type and date it shows in no rollup, so
Today and Areas never mention it. Filing rewrites four front matter keys and moves the note to
``notes/`` or ``projects/`` of the same class. The Owner's tap in Brain is the approval (spec v2
section 4.2), as it is for saving a capture: only Brain's user may ask, and no job or model tool
can. It can only move a note that sits directly in ``captures/``, never to another class, and it
never replaces a note. The move itself goes through ``changes.commit``, so it can be undone.

The vault service decides who may ask and for which classes. Queue tasks fc1a and fc1c write the
bodies; the docstrings and constants are the contract (pinned in ``test_pivot_contracts.py``).
"""

import re
from datetime import date
from pathlib import Path
from typing import NoReturn

from aiplatform.aivault.changes import Edit
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import notes

FILE_FOLDERS = {"note": "notes", "task": "notes", "project": "projects"}
"""What a capture can become, and the folder it goes to."""
FILE_KEYS = ("type", "area", "status", "due")
"""The front matter keys filing sets; every other line of the note stays as it is."""

_DUE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class FilingError(ValueError):
    """The capture can't be filed; the message is a fixed sentence that is safe to show."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def _build_front_matter(kind: str, area: str, due: str, fm_lines: list[str]) -> str:
    """Build the new front matter block from old lines minus FILE_KEYS.

    Args:
        kind: The note kind.
        area: The area slug.
        due: The due date or empty string.
        fm_lines: Lines from the original front matter block.

    Returns:
        The complete front matter block as a string.
    """
    result = ["---", f"type: {kind}", f"area: {area}"]
    if kind != "note":
        result.append("status: active")
    if due:
        result.append(f"due: {due}")
    for line in fm_lines:
        skip = False
        for key in FILE_KEYS:
            if line.startswith(key + ":"):
                skip = True
                break
        if not skip:
            result.append(line)
    result.append("---")
    return "\n".join(result)


def _validate_parsed(note: notes.Note, kind: str, area: str, due: str) -> None:
    """Validate the parsed note matches the expected values.

    Args:
        note: The parsed note.
        kind: The expected kind.
        area: The expected area.
        due: The expected due date or empty string.

    Raises:
        FilingError: If the note doesn't match expectations.
    """
    if note.type != kind or note.area != area:
        raise FilingError(
            "The note's front matter can't be read. Fix it in your editor first."
        ) from None
    if kind != "note" and note.status != "active":
        raise FilingError(
            "The note's front matter can't be read. Fix it in your editor first."
        ) from None
    if due:
        if note.due is None or note.due.isoformat() != due:
            raise FilingError(
                "The note's front matter can't be read. Fix it in your editor first."
            ) from None
    elif note.due is not None:
        raise FilingError(
            "The note's front matter can't be read. Fix it in your editor first."
        ) from None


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
    """  # noqa: DOC502 the queue task writing the body raises it
    if kind not in FILE_FOLDERS:
        raise FilingError("Pick note, task or project.")
    if kind == "note" and due:
        raise FilingError("A note has no due date; make it a task.")
    text = text.replace("\r\n", "\n")
    try:
        _values, body, _ = notes.split_front_matter(text)
    except notes.NoteError:
        raise FilingError(
            "The note's front matter can't be read. Fix it in your editor first."
        ) from None
    if due:
        if not _DUE_RE.fullmatch(due):
            raise FilingError("The due date must be a real date.") from None
        try:
            date.fromisoformat(due)
        except ValueError:
            raise FilingError("The due date must be a real date.") from None
    lines = text.split("\n")
    if lines[0].rstrip(" ") == "---":
        end = next((i for i in range(1, len(lines)) if lines[i] == "---"), None)
        fm_lines = lines[1:end] if end is not None else []
    else:
        fm_lines = []
    fm_block = _build_front_matter(kind, area, due, fm_lines)
    result = fm_block + "\n" + body
    try:
        note = notes.parse_note(result, rel="notes/x.md", cls=DataClass.INTERNAL)
    except notes.NoteError:
        raise FilingError(
            "The note's front matter can't be read. Fix it in your editor first."
        ) from None
    _validate_parsed(note, kind, area, due)
    if len(result.encode()) > notes.MAX_NOTE_BYTES:
        raise FilingError(
            "The note's front matter can't be read. Fix it in your editor first."
        ) from None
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
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = root, cls, rel, kind, area, due
    _not_written("fc1c-filing-edits")
