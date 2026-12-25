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
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import NoReturn

from aiplatform.aivault.changes import Edit
from aiplatform.tool_server.identity import DataClass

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
"""Most characters in each free-text value; ``text`` and ``add`` may have up to :data:`MAX_LINES`
lines."""
MAX_LINES = 5
TITLE_CUT = 80
"""A note's title is cut to this many characters (the last one ``…``) inside a sentence."""
TITLES = {
    "due": ("Move " + "\u201c{note}\u201d to {day}", "Moved " + "\u201c{note}\u201d to {day}"),
    "next_action": (
        "Give " + "\u201c{note}\u201d a next step",
        "Gave " + "\u201c{note}\u201d a next step",
    ),
    "status": (
        "Set " + "\u201c{note}\u201d to {status}",
        "Set " + "\u201c{note}\u201d to {status}",
    ),
    "add": ("Add to " + "\u201c{note}\u201d", "Added to " + "\u201c{note}\u201d"),
    "several": ("Update " + "\u201c{note}\u201d", "Updated " + "\u201c{note}\u201d"),
    "note.done": ("Mark " + "\u201c{note}\u201d done", "Marked " + "\u201c{note}\u201d done"),
    "note.file": (
        "File " + "\u201c{note}\u201d as a {type}",
        "Filed " + "\u201c{note}\u201d as a {type}",
    ),
    "note.create": (
        "Add the {type} " + "\u201c{note}\u201d",
        "Added the {type} " + "\u201c{note}\u201d",
    ),
}
"""What a suggestion would do and what it did. ``note.edit`` uses the row of its only value, or
``several``. ``{day}`` is written like ``January 9``, with the year when it isn't this year's."""

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\u202e]")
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
    """Body not written yet; queued to task *task* for writing."""  # noqa: DOC502 the queue task writing the body raises it
    raise NotImplementedError(f"written by queue task {task}")


def _check_value(key: str, val: str, areas: Collection[str]) -> None:
    """Validate a single value, raising EditError on failure."""
    stripped = val.strip()
    if not stripped:
        raise EditError("That isn't a change Atlas can suggest.")
    if stripped != val:
        raise EditError("That isn't a change Atlas can suggest.")
    limit = LIMITS.get(key)
    if limit is not None and len(val) > limit:
        raise EditError("That isn't a change Atlas can suggest.")
    if key == "type" and val not in CREATE_TYPES:
        raise EditError("That isn't a change Atlas can suggest.")
    if key == "status" and val not in EDIT_STATUSES:
        raise EditError("That isn't a change Atlas can suggest.")
    if key == "area" and val not in areas:
        raise EditError("That isn't a change Atlas can suggest.")
    if key == "due":
        if not _DUE_RE.fullmatch(val):
            raise EditError("That isn't a change Atlas can suggest.")
        try:
            date.fromisoformat(val)
        except ValueError:
            raise EditError("That isn't a change Atlas can suggest.") from None


def _check_text_value(key: str, val: str, areas: Collection[str]) -> None:
    """Validate text or add values (may contain newlines)."""
    _check_value(key, val, areas)
    lines = val.split("\n")
    if len(lines) > MAX_LINES:
        raise EditError("That isn't a change Atlas can suggest.")
    for line in lines:
        if line == "---":
            raise EditError("That isn't a change Atlas can suggest.")
        if _CONTROL_RE.search(line):
            raise EditError("That isn't a change Atlas can suggest.")


def _check_other_value(key: str, val: str, areas: Collection[str]) -> None:
    """Validate non-text values (no embedded newlines)."""
    _check_value(key, val, areas)
    if _CONTROL_RE.search(val):
        raise EditError("That isn't a change Atlas can suggest.")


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
    """  # noqa: DOC502 the queue task writing the body raises it
    if not isinstance(values, dict):
        raise EditError("That isn't a change Atlas can suggest.")
    req, opt = VALUES[kind]
    all_keys = set(req + opt)
    if not set(values.keys()).issuperset(all_keys):
        raise EditError("That isn't a change Atlas can suggest.")
    if not all_keys.issuperset(set(values.keys())):
        raise EditError("That isn't a change Atlas can suggest.")
    result: dict[str, str] = {}
    for key, val in values.items():
        if not isinstance(val, str):
            raise EditError("That isn't a change Atlas can suggest.")
        if key in ("text", "add"):
            _check_text_value(key, val, areas)
        else:
            _check_other_value(key, val, areas)
        result[key] = val
    if result.get("type") == "note":
        if "due" in result:
            raise EditError("That isn't a change Atlas can suggest.")
        if "next_action" in result:
            raise EditError("That isn't a change Atlas can suggest.")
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
    """  # noqa: DOC502 the queue task writing the body raises it
    if "\r" in text:
        raise EditError("That note can't be changed here.")

    from aiplatform.vault import notes as _notes

    try:
        front_values, body, _ = _notes.split_front_matter(text)
    except _notes.NoteError:
        raise EditError("That note can't be changed here.") from None

    if not front_values:
        return _build_no_front(front, body, add)
    return _build_with_front(text, front, front_values, body, add)


def _build_no_front(front: Mapping[str, str], body: str, add: str) -> str:
    """Build text when the note has no front matter."""
    from aiplatform.vault import migrate as _migrate

    if not front:
        if not add:
            return body
        return body + "\n\n" + add + "\n"
    fm = _migrate.front_matter(front)
    result = fm + "\n" + body
    if add:
        result = result + "\n\n" + add + "\n"
    _verify_result(result, front, body, add, {})
    return result


def _build_with_front(
    text: str,
    front: Mapping[str, str],
    front_values: dict[str, str],
    body: str,
    add: str,
) -> str:
    """Build text when the note already has front matter."""
    from aiplatform.vault import migrate as _migrate

    lines = text.split("\n")
    end = next((i for i in range(1, len(lines)) if lines[i] == "---"), None)
    if end is None:
        raise EditError("That note can't be changed here.")

    new_fm_lines: list[str] = []
    for i in range(1, end):
        line = lines[i]
        if (
            not line.strip()
            or line.startswith("#")
            or line.startswith("- ")
            or line.startswith("  ")
        ):
            new_fm_lines.append(line)
            continue
        match = _FRONT_KEY_RE.match(line)
        if match:
            key = match.group(1)
            if key in front:
                new_fm_lines.append(_migrate.front_matter({key: front[key]}).split("\n")[1])
            else:
                new_fm_lines.append(line)
        else:
            new_fm_lines.append(line)

    for key in front:
        if key not in front_values:
            new_fm_lines.append(_migrate.front_matter({key: front[key]}).split("\n")[1])

    new_fm_lines.append("---")
    result_lines = lines[:1] + new_fm_lines + lines[end + 1 :]
    result = "\n".join(result_lines)
    if add:
        result = result + "\n\n" + add + "\n"
    _verify_result(result, front, body, add, {})
    return result


def _verify_result(
    result: str,
    front: Mapping[str, str],
    body: str,
    add: str,
    front_values: dict[str, str] | None = None,
) -> None:
    """Verify the result can be parsed back correctly."""
    from aiplatform.vault import notes as _notes

    if len(result.encode()) > _notes.MAX_NOTE_BYTES:
        raise EditError("That note can't be changed here.")
    result_values, result_body, _ = _notes.split_front_matter(result)
    # Check set values are correct
    for key, val in front.items():
        if result_values.get(key) != val:
            raise EditError("That note can't be changed here.")
    # Check other known values are preserved
    if front_values is not None:
        for key, val in front_values.items():
            if key not in front and result_values.get(key) != val:
                raise EditError("That note can't be changed here.")
    expected_body = body + "\n\n" + add if add else body
    if result_body != expected_body:
        raise EditError("That note can't be changed here.")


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
