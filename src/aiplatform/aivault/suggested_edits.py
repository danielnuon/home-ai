"""From a suggestion's kind and values to the exact text (spec v2 sections 15.2 and 15.3).

The model only picks a kind and a few short values. This module checks them again and builds the
whole "after" text itself from the note as it is now, so a job can't store a change that differs
from what it describes. It reads notes and writes nothing: ``changes.commit`` makes the change
once the Owner has approved it.

The class of a note never changes here: a new note goes in the class of the note that led to it,
so internal text can't reach a public note. Queue tasks ag2 to ag4 write the bodies; the
docstrings and constants are the contract (pinned in ``test_pivot_contracts.py``).
"""

import re
import unicodedata
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import NoReturn

from aiplatform.aivault.changes import Edit
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import migrate, notes

WATCH_NOTE = "notes/atlas-watch.md"
"""The Owner's watch list, in the internal class. No suggestion may touch it, in any letter case:
otherwise text in another note could widen what Atlas looks for."""
VALUES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "note.create": (("type", "title", "area"), ("due", "next_action", "text")),
    "note.edit": ((), ("status", "due", "next_action", "add")),
    "note.file": (("type", "area"), ("due",)),
    "note.done": ((), ()),
}
"""Each kind's required and optional values. ``note.edit`` needs at least one of its own."""
EDIT_STATUSES = ("active", "waiting", "someday")
"""``done`` has its own kind, and Atlas never suggests ``dropped``."""
CREATE_TYPES = ("note", "task", "project")
CHANGEABLE = ("areas", "projects", "notes")
"""Sub-folders whose notes ``note.edit`` and ``note.done`` may change; ``note.file`` takes only
``captures``."""
LIMITS = {"title": 120, "next_action": 200, "text": 500, "add": 500}
"""Most characters in each free-text value; ``text`` and ``add`` may have up to 5 lines."""
MAX_LINES = 5
TITLE_CUT = 80
"""A note's title is cut to this many characters (the last one ``…``) inside a sentence."""
TITLES = {
    "due": ("Move “{note}” to {day}", "Moved “{note}” to {day}"),
    "next_action": ("Give “{note}” a next step", "Gave “{note}” a next step"),
    "status": ("Set “{note}” to {status}", "Set “{note}” to {status}"),
    "add": ("Add to “{note}”", "Added to “{note}”"),
    "several": ("Update “{note}”", "Updated “{note}”"),
    "note.done": ("Mark “{note}” done", "Marked “{note}” done"),
    "note.file": ("File “{note}” as a {type}", "Filed “{note}” as a {type}"),
    "note.create": ("Add the {type} “{note}”", "Added the {type} “{note}”"),
}
"""What a suggestion would do and what it did. ``note.edit`` uses the row of its only value, or
``several``. ``{day}`` is written like ``January 9``, with the year when it isn't this year's."""

_INVALID = "That isn't a change Atlas can suggest."
_UNREADABLE = "That note can't be changed here."
_DUE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_FRONT_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):")


class EditError(ValueError):
    """This change can't be made; the message is a fixed sentence without any note text."""


@dataclass(frozen=True)
class Built:
    """A suggestion's exact change and its two titles."""

    edits: tuple[Edit, ...]
    title: str
    did: str
    digest: str
    """SHA-256 (hex) of the source note's text."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def _unsafe(value: str) -> bool:
    """Reject control, formatting, reserved, private and line-separator code points."""
    return any(unicodedata.category(c).startswith("C") or c in "\u2028\u2029" for c in value)


def _check_value(key: str, val: str, areas: Collection[str]) -> None:
    """Reject model input that is not a literal value of its declared type."""
    if not val or val.strip() != val or (key in LIMITS and len(val) > LIMITS[key]):
        raise EditError(_INVALID)
    if key in ("text", "add"):
        lines = val.split("\n")
        if len(lines) > MAX_LINES or "---" in lines or any(map(_unsafe, lines)):
            raise EditError(_INVALID)
    elif _unsafe(val):
        raise EditError(_INVALID)
    _check_choice(key, val, areas)


def _check_choice(key: str, val: str, areas: Collection[str]) -> None:
    """Require a known option, an area of this class, or an exact calendar day."""
    choices = {"type": CREATE_TYPES, "status": EDIT_STATUSES, "area": areas}
    if key in choices and val not in choices[key]:
        raise EditError(_INVALID)
    if key == "due":
        if not _DUE_RE.fullmatch(val):
            raise EditError(_INVALID)
        try:
            date.fromisoformat(val)
        except ValueError:
            raise EditError(_INVALID) from None


def check_values(kind: str, values: object, areas: Collection[str]) -> dict[str, str]:
    r"""The values of a suggestion, or an error. The model wrote them, so nothing is guessed.

    ``values`` must be a dict of text to text with every required key of its kind and no key that
    :data:`VALUES` doesn't name. No value is blank or differs from itself stripped. No value holds
    a character whose ``unicodedata.category`` starts with ``C`` or is ``Zl`` or ``Zp``, except
    ``\n`` in ``text`` and ``add``, which have at most :data:`MAX_LINES` lines, none of them
    exactly ``---``. ``type`` is one of :data:`CREATE_TYPES`, ``status`` one of
    :data:`EDIT_STATUSES`, ``area`` one of ``areas`` and ``due`` a real date written
    ``YYYY-MM-DD`` with ASCII digits. A ``due`` or a ``next_action`` with type ``note`` is
    refused. Free text is within :data:`LIMITS`.

    Args:
        kind: A key of :data:`VALUES`.
        values: What the job sent.
        areas: The area slugs of the note's class.

    Returns:
        The same values.

    Raises:
        EditError: "That isn't a change Atlas can suggest." for anything above.
    """
    if not isinstance(kind, str) or kind not in VALUES or type(values) is not dict:
        raise EditError(_INVALID)
    required, optional = VALUES[kind]
    if not set(required) <= values.keys() <= set(required + optional):
        raise EditError(_INVALID)
    if kind == "note.edit" and not values:
        raise EditError(_INVALID)
    result: dict[str, str] = {}
    for key, value in values.items():
        if type(key) is not str or type(value) is not str:
            raise EditError(_INVALID)
        _check_value(key, value, areas)
        result[key] = value
    if result.get("type") == "note" and ("due" in result or "next_action" in result):
        raise EditError(_INVALID)
    return result


def changed_text(text: str, front: Mapping[str, str], add: str) -> str:
    r"""A note's text with some front matter values set and some lines added at the end.

    A key that is there has its line replaced in place; a new one goes right before the closing
    ``---``, in the order of ``front``. Each line is written by ``migrate.front_matter``, so it is
    quoted when it must be. A note without front matter gets a block from ``migrate.front_matter``
    and a blank line in front of its whole text; with an empty ``front`` it gets none. ``add``
    goes after the body, with one blank line before it and one newline after it. Every other line
    stays exactly as it was.

    The result is read back with ``notes.parse_note`` and ``notes.split_front_matter``: the set
    values must be exactly ``front``, every other known value and the body before ``add`` must be
    what they were, and the text must fit ``notes.MAX_NOTE_BYTES``.

    Args:
        text: The note as it is on disk.
        front: Front matter keys and new values, each a key of ``notes.FIELDS``.
        add: Lines for the end of the note, or ``""``.

    Returns:
        The new text.

    Raises:
        EditError: "That note can't be changed here." when the note has a ``\r``, its front matter
            can't be read, or the result fails a check above.
    """
    if not isinstance(front, Mapping) or not isinstance(add, str) or not isinstance(text, str):
        raise EditError(_UNREADABLE)
    try:
        return _checked_text(text, dict(front), add)
    except (TypeError, ValueError, OverflowError):
        raise EditError(_UNREADABLE) from None


def _checked_text(text: str, front: dict[str, str], add: str) -> str:
    """Read the result back and reject any write outside the intended fields and suffix."""
    if "\r" in text or len(text.encode()) > notes.MAX_NOTE_BYTES:
        raise EditError(_UNREADABLE)
    if any(
        key not in notes.FIELDS or not isinstance(v, str) or _unsafe(v) for key, v in front.items()
    ):
        raise EditError(_UNREADABLE)
    if add:
        _check_value("add", add, ())
    known, original, first = notes.split_front_matter(text)
    if first == 1:
        header = migrate.front_matter(front) if front else ""
        body = "\n" + original if header else original
    else:
        header = _rewrite_header(text, first, front)
        body = original
        if add and not header.endswith("\n"):
            header += "\n"
    if add:
        if original:
            gap = max(0, 2 - (len(body) - len(body.rstrip("\n"))))
        else:
            gap = int(bool(header) and not body)
        body += "\n" * gap + add + "\n"
    result = header + body
    notes.parse_note(result, rel="notes/check.md", cls=DataClass.INTERNAL)
    after, result_body, _ = notes.split_front_matter(result)
    if after != known | front or result_body != body:
        raise EditError(_UNREADABLE)
    return result


def _rewrite_header(text: str, first: int, front: dict[str, str]) -> str:
    """Keep unknown markup verbatim and reject duplicate known keys, including empty ones."""
    lines = text.split("\n", first - 1)
    end = first - 2
    seen: set[str] = set()
    for index in range(1, end):
        match = _FRONT_KEY_RE.match(lines[index])
        if not match or match[1] not in notes.FIELDS:
            continue
        key = match[1]
        if key in seen:
            raise EditError(_UNREADABLE)
        seen.add(key)
        if key in front:
            lines[index] = migrate.front_matter({key: front[key]}).split("\n")[1]
    new = {key: value for key, value in front.items() if key not in seen}
    extra = migrate.front_matter(new).split("\n")[1:-2] if new else []
    header = "\n".join([*lines[:end], *extra, "---"])
    return header + ("\n" if len(lines) == first else "")


def build(  # noqa: PLR0913 -- one change, all of it checked
    root: Path, cls: DataClass, kind: str, rel: str, values: Mapping[str, str], *, now: datetime
) -> Built:
    """The exact change for checked values, made from the note as it is now. Nothing is written.

    ``rel`` must pass ``layout.parts`` and end in ``.md``, must not be :data:`WATCH_NOTE` in any
    letter case, and the note must be there (``changes.read_note``) and parse.

    - ``note.edit``: the note is in a :data:`CHANGEABLE` folder; one edit, :func:`changed_text`
      with ``status``, ``due`` and ``next_action`` as front matter.
    - ``note.done``: the same with ``status: done``. A note that repeats, or is ``done`` or
      ``dropped`` already, is refused.
    - ``note.file``: ``filing.filing_edits`` with the ``type`` as its kind; its ``FilingError``
      becomes an :class:`EditError` with the same message.
    - ``note.create``: ``rel`` may be in any folder but ``drafts``. The new note has ``type``,
      ``area``, ``status: active`` (not for a ``note``), ``due`` and ``next_action`` as front
      matter, a blank line, ``# <title>``, and with ``text`` a blank line and the text. It ends
      with one newline and goes to ``projects/`` for a project, else ``notes/``, as
      ``<UTC day>-<slug>-<6 hex digits>.md``: ``migrate.slug`` of the title and
      ``secrets.token_hex(3)``.

    A change that would leave a note as it is is refused.

    Args:
        root: The vault root.
        cls: The class of the note, and of a new one.
        kind: One of ``suggestions.KINDS``.
        rel: The note the suggestion is about.
        values: From :func:`check_values`.
        now: The time, with a time zone.

    Returns:
        The edits, the titles from :data:`TITLES` and the source note's digest. ``{note}`` is the
        note's title, or the new one's for ``note.create``.

    Raises:
        EditError: "That isn't a note Atlas can change." for the path or folder; "That note can't
            be read." when it is missing or unreadable; "That changes nothing."; "That note
            repeats, so mark it done yourself."; :func:`changed_text` and filing.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = root, cls, kind, rel, values, now
    _not_written("ag3-suggested-edits")


def shown(edits: Sequence[Edit]) -> list[dict[str, object]]:
    r"""The change as the Owner sees it: every line that goes and every line that comes.

    One object per note, in order, with ``rel``, ``note`` (its title, from the text after the
    change, or before it for a removed note; the file name without ``.md`` when it can't be
    parsed), ``change`` (``added``, ``changed``, ``moved`` or ``removed``), ``came_from`` (the old
    path of a moved note, else ``""``), ``removed`` and ``added`` (lists of lines).

    An added and a removed note with the same file name are one ``moved`` note, where the added
    one was. The lines come from ``difflib.SequenceMatcher(None, old, new, autojunk=False)`` over
    ``text.split("\n")``, so no changed line is ever left out; a note that isn't there counts as
    no lines.

    Args:
        edits: The edits of a suggestion or of a recorded change.

    Returns:
        JSON-ready objects. They hold note text: the caller must not log them.
    """
    _ = edits
    _not_written("ag4-shown-lines")
