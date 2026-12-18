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
from pathlib import PurePosixPath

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
_TASK = re.compile(r"[ \t]*[-*+] \[([ xX])\] (.+)")
_DUE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_UPDATED_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?$")
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_DIGITS_RE = re.compile(r"^[0-9]+$")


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
        raise NoteError("no closing --- for front matter")
    values: dict[str, str] = {}
    last_key: str | None = None
    for i in range(1, end):
        line = lines[i]
        if not line.strip() or line.startswith("#"):
            continue
        if line.startswith("- "):
            continue
        if line.startswith("  "):
            if last_key is not None and last_key in FIELDS:
                raise NoteError(f"line {i + 1}: indented line under known key {last_key}")
            continue
        key = _front_line(line, i + 1, values)
        last_key = key
        if key not in FIELDS:
            continue
    body = "\n".join(lines[end + 1 :])
    return values, body, end + 2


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
    tasks: list[Task] = []
    in_fence = False
    for i, line in enumerate(body.splitlines()):
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = _TASK.fullmatch(line)
        if m and m.group(2).strip():
            tasks.append(Task(m.group(2).strip(), m.group(1) != " ", first_line + i))
    return tuple(tasks)


def _choice(value: str, key: str, choices: tuple[str, ...]) -> str:
    """Validate that *value* is one of *choices*, raising NoteError on failure."""
    if value not in choices:
        raise NoteError(f"{key}: not one of {choices}")
    return value


def _slug(value: str, key: str) -> str:
    """Validate that *value* matches the slug pattern, raising NoteError on failure."""
    if not _SLUG_RE.fullmatch(value):
        raise NoteError(f"{key}: not a valid slug")
    return value


def _int_in(value: str, key: str, lo: int, hi: int) -> int:
    """Validate that *value* is digits-only and in [lo, hi], raising NoteError on failure."""
    if not _DIGITS_RE.fullmatch(value):
        raise NoteError(f"{key}: not a valid integer")
    n = int(value)
    if n < lo or n > hi:
        raise NoteError(f"{key}: out of range [{lo}, {hi}]")
    return n


def _date(value: str, key: str) -> date:
    """Validate that *value* is an ISO date (YYYY-MM-DD), raising NoteError on failure."""
    if not _DUE_RE.fullmatch(value):
        raise NoteError(f"{key}: not a valid date")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise NoteError(f"{key}: not a valid date") from None


def _datetime(value: str, key: str) -> datetime:
    """Validate that *value* is an ISO datetime without timezone, raising NoteError."""
    if not _UPDATED_RE.fullmatch(value):
        raise NoteError(f"{key}: not a valid datetime")
    return datetime.fromisoformat(value)


def _title(body: str, rel: str) -> str:
    """Extract the title from the body or fall back to the file name."""
    for line in body.splitlines():
        if line.startswith("# "):
            t = line[2:].strip()
            if t:
                return t
    # Fallback: last part of rel without .md
    name = PurePosixPath(rel).name
    if name.endswith(".md"):
        name = name[:-3]
    return name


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
    """
    if len(text.encode()) > MAX_NOTE_BYTES:
        raise NoteError("text exceeds MAX_NOTE_BYTES")

    values, body, first = split_front_matter(text)
    tasks = checklist(body, first)

    # The note type defaults to "note".
    note_type = _choice(values.get("type", "note"), "type", TYPES)

    # status
    status = values.get("status")
    if status is not None:
        status = _choice(status, "status", STATUSES)

    # due
    due = None
    if "due" in values:
        due = _date(values["due"], "due")

    # updated
    updated = None
    if "updated" in values:
        updated = _datetime(values["updated"], "updated")

    # lead_days
    lead_days = None
    if "lead_days" in values:
        lead_days = _int_in(values["lead_days"], "lead_days", 0, MAX_LEAD_DAYS)

    # priority
    priority = None
    if "priority" in values:
        priority = _int_in(values["priority"], "priority", 1, 3)

    # area
    area = None
    if "area" in values:
        area = _slug(values["area"], "area")

    # asset
    asset = None
    if "asset" in values:
        asset = _slug(values["asset"], "asset")

    # next_action and repeat are kept as-is
    next_action = values.get("next_action")
    repeat = values.get("repeat")

    # title
    title = _title(body, rel)

    return Note(
        rel=rel,
        cls=cls,
        type=note_type,
        title=title,
        area=area,
        status=status,
        due=due,
        next_action=next_action,
        repeat=repeat,
        lead_days=lead_days,
        asset=asset,
        priority=priority,
        updated=updated,
        tasks=tasks,
    )
