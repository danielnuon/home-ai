"""Vault notes: front matter and checklist tasks (spec v2 section 7.2).

A note is a Markdown file. Its front matter, between ``---`` lines at the very top, is read
by a strict subset parser: one ``key: value`` per line, no YAML tags, anchors, flow
collections or code. Keys the platform doesn't use (Obsidian's ``tags``, ``aliases`` and the
like, with any indented or ``- item`` lines under them) are skipped. A note without front
matter is a plain ``note``. The parser never changes the file; a bad value raises
:class:`NoteError`, which the indexer reports in Brain.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import NoReturn

from aiplatform.tool_server.identity import DataClass

TYPES = ("project", "task", "note", "area", "asset", "obligation", "idea")
STATUSES = ("active", "waiting", "someday", "done", "dropped")
FIELDS = (
    "type",
    "area",
    "status",
    "due",
    "next_action",
    "repeat",
    "lead_days",
    "asset",
    "priority",
    "updated",
)
MAX_NOTE_BYTES = 1_000_000
MAX_VALUE_CHARS = 500
MAX_LEAD_DAYS = 366
PRIORITIES = (1, 2, 3)
_KEY_LINE = re.compile(r"([A-Za-z_][A-Za-z0-9_-]*):(.*)")
_REFUSED_START = tuple("[{&*!|>")


class NoteError(ValueError):
    """A note whose front matter can't be read; the message names the line or key."""


@dataclass(frozen=True)
class Task:
    """One checklist item (``- [ ] text`` or ``- [x] text``) in a note's body."""

    text: str
    done: bool
    line: int
    """1-based line number in the whole file."""


@dataclass(frozen=True)
class Note:
    """A parsed note. Optional fields are None when the front matter leaves them out."""

    rel: str
    """Path relative to the class folder, as given to :func:`parse_note`."""
    cls: DataClass
    type: str
    title: str
    area: str | None = None
    status: str | None = None
    due: date | None = None
    next_action: str | None = None
    repeat: str | None = None
    lead_days: int | None = None
    asset: str | None = None
    priority: int | None = None
    updated: datetime | None = None
    tasks: tuple[Task, ...] = ()


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def split_front_matter(text: str) -> tuple[dict[str, str], str, int]:
    r"""Split a note into its known front matter values, its body, and the body's first line.

    Rules:
    - Front matter exists only when the first line is exactly ``---`` (trailing spaces
      allowed); it ends at the next line that is exactly ``---``. No closing line raises.
      Without front matter the result is ``({}, text, 1)``.
    - ``\r\n`` is read as ``\n``.
    - Blank lines and lines starting with ``#`` are skipped.
    - A line at column 0 must match ``key: value`` with ``key`` of ``[A-Za-z_][A-Za-z0-9_-]*``;
      otherwise raise. Lines that are indented or start with ``- `` are skipped (they
      belong to an unknown key's list); under a known key they raise.
    - Only keys in :data:`FIELDS` are returned; a repeated known key raises.
    - A value has surrounding spaces removed, then one pair of matching surrounding
      quotes (``"..."`` or ``'...'``) removed. A value starting with ``[``, ``{``, ``&``,
      ``*``, ``!``, ``|`` or ``>`` raises (no flow collections, anchors, tags or blocks).
      An empty value is left out of the result. A value longer than
      :data:`MAX_VALUE_CHARS` raises.

    Args:
        text: The whole note.

    Returns:
        Known values by key, the body text after the closing line, and the 1-based line
        number where the body starts.

    Raises:
        NoteError: As in the rules above.
    """
    lines = text.replace("\r\n", "\n").split("\n")
    if lines[0].rstrip(" ") != "---":
        return {}, text, 1
    end = next((i for i in range(1, len(lines)) if lines[i] == "---"), None)
    if end is None:
        raise NoteError("front matter has no closing --- line")
    values: dict[str, str] = {}
    key: str | None = None
    for number, line in enumerate(lines[1:end], start=2):
        if not line.strip() or line.startswith("#"):
            continue
        if line[0] in " \t" or line.startswith("- "):
            if key in FIELDS:
                raise NoteError(f"line {number}: a list under {key}")
            continue
        key = _front_line(line, number, values)
    return values, "\n".join(lines[end + 1 :]), end + 2


def _front_line(line: str, number: int, values: dict[str, str]) -> str:
    """Read one ``key: value`` line into ``values`` (known keys only); return the key."""
    match = _KEY_LINE.fullmatch(line)
    if match is None:
        raise NoteError(f"line {number} is not 'key: value'")
    key, value = match.group(1), match.group(2).strip()
    if key not in FIELDS:
        return key
    if key in values:
        raise NoteError(f"line {number} repeats {key}")
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    elif value.startswith(_REFUSED_START):
        raise NoteError(f"line {number}: {key} uses YAML syntax this parser refuses")
    if len(value) > MAX_VALUE_CHARS:
        raise NoteError(f"line {number}: {key} is too long")
    if value:
        values[key] = value
    return key


def checklist(body: str, first_line: int) -> tuple[Task, ...]:
    """The checklist tasks in a note body, in order.

    A task line is optional indentation, ``-``, ``*`` or ``+``, one space, ``[ ]``, ``[x]``
    or ``[X]``, one space, then non-empty text (spaces stripped). Lines inside fenced code
    blocks (between lines whose stripped text starts with three backticks or three tildes)
    are not tasks. ``Task.line`` is ``first_line`` plus the line's 0-based index in ``body``.

    Args:
        body: The note body.
        first_line: The 1-based line number of the body's first line in the file.

    Returns:
        The tasks found.
    """
    _TASK = re.compile(r"^[ ]*[-*+][ ]\[[ xX]\][ ]+(.+)$")
    tasks: list[Task] = []
    in_fence = False
    for i, line in enumerate(body.splitlines()):
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = _TASK.match(line)
        if m:
            text = m.group(1).strip()
            if text:
                bracket = m.group(0)[m.group(0).find("[") : m.group(0).find("]") + 1]
                done = bracket[1] in ("x", "X")
                tasks.append(Task(text, done, first_line + i))
    return tuple(tasks)


def parse_note(text: str, *, rel: str, cls: DataClass) -> Note:
    """Parse one note into a :class:`Note`.

    Values are checked against section 7.2: ``type`` in :data:`TYPES` (default ``note``),
    ``status`` in :data:`STATUSES`, ``due`` an ISO date, ``updated`` an ISO date-time
    without time zone (``YYYY-MM-DDTHH:MM``, seconds optional), ``lead_days`` an integer
    0 to :data:`MAX_LEAD_DAYS`, ``priority`` one of :data:`PRIORITIES`, ``area`` and
    ``asset`` match ``[a-z0-9][a-z0-9-]{0,63}``. ``repeat`` and ``next_action`` are kept as
    text. The title is the first ``# `` heading in the body (text after it, stripped), else
    the file name from ``rel`` without ``.md``.

    Args:
        text: The whole note.
        rel: Its path relative to the class folder.
        cls: The class the note was read from.

    Returns:
        The note, with its checklist tasks.

    Raises:
        NoteError: The text is over :data:`MAX_NOTE_BYTES` encoded, or a value fails a check.
    """  # noqa: DOC502 written by queue task vn3-parse-note
    _ = (text, rel, cls)
    _not_written("vn3-parse-note")
