"""Filing a capture: the Owner's own move of one note from ``captures/`` to its place.

A capture starts as a plain note. Until it has the right type and date it shows in no rollup, so
Today and Areas never mention it. Filing rewrites four front matter keys and moves the note to
``notes/`` or ``projects/`` of the same class. The Owner's tap in Brain is the approval (spec v2
section 4.2), as it is for saving a capture: only Brain's user may ask, and no job or model tool
can. It can only move a note that sits directly in ``captures/``, never to another class, and it
never replaces a note.

The vault service decides who may ask and for which classes. Queue tasks fc1a and fc1b write the
bodies; the docstrings and constants are the contract (pinned in ``test_pivot_contracts.py``).
"""

from pathlib import Path
from typing import NoReturn

from aiplatform.tool_server.identity import DataClass

FILE_FOLDERS = {"note": "notes", "task": "notes", "project": "projects"}
"""What a capture can become, and the folder it goes to."""
FILE_KEYS = ("type", "area", "status", "due")
"""The front matter keys filing sets; every other line of the note stays as it is."""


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
    _ = text, kind, area, due
    _not_written("fc1a-filed-text")


def file_capture(  # noqa: PLR0913, PLR0917 -- one move, all of it checked
    root: Path, cls: DataClass, rel: str, kind: str, area: str, due: str
) -> str:
    """Move one capture to its place and return its new path in the class folder.

    1. ``layout.parts(rel, cls)`` must give exactly two names: ``captures`` and one ending in
       ``.md``. Read at most ``notes.MAX_NOTE_BYTES + 1`` bytes through ``layout.open_note``;
       more, or bytes that are not UTF-8, is refused. Make the new text with :func:`filed_text`.
    2. Open the target folder with ``layout._walk`` and create the same file name in it with
       ``layout._open_leaf(parent, name, create=True)``; write every byte, ``os.fsync`` the file
       and then the folder. A failure in either removes the new file. When the name is taken,
       read that note through ``layout.open_note``: the same bytes mean an earlier move was cut
       off, so go on; anything else is refused and left alone.
    3. Read the capture again. When its bytes differ from step 1 the Owner edited it meanwhile:
       remove the new file, but only if this call made it, and refuse. (An edit in the instant
       between this read and step 4 is not caught; that is accepted.)
    4. Remove the capture with ``os.unlink(name, dir_fd=...)`` on ``captures`` opened with
       ``layout._walk``. If that fails, both notes stay; the same request finishes the move.

    Descriptors are always closed. No path, title or text goes in a message.

    Args:
        root: The vault root.
        cls: The capture's class; the note stays in it.
        rel: The capture, for example ``captures/2026-01-02-gutter-a1b2c3.md``.
        kind: A key of :data:`FILE_FOLDERS`.
        area: The area's slug, already checked against the class.
        due: ``YYYY-MM-DD``, or ``""``.

    Returns:
        ``<folder>/<name>``.

    Raises:
        FilingError: From :func:`filed_text`; "Only a capture can be filed." for any other or
            unsafe path (a ``VaultPathError`` included); "The note is too large to file.";
            "The note is not UTF-8."; "A note with that name is already there."; "The capture
            changed while it was being filed. Try again."
        FileNotFoundError: No such capture.
        OSError: The disk refused.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = root, cls, rel, kind, area, due
    _not_written("fc1b-file-capture")
