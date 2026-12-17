"""Turning ``personal.db`` internal rows into vault notes (spec v2 sections 7.4 and 10, Phase 2).

Pure functions only: rows in, ``(rel, text)`` out. Writing the files, the dry run and the
row-for-row count check are Claude's, through the vault service. Every note produced must
read back through :func:`aiplatform.vault.notes.parse_note` to the same values (tests check
it). Queue tasks vm1-vm3 write the bodies.
"""

import re
from collections.abc import Mapping
from typing import NoReturn

AREA_FOR_DOMAIN: dict[str, str] = {
    "admin": "family-admin",
    "home": "home-yard",
    "career": "career",
    "business": "side-projects",
}
"""Internal ``personal.db`` domains and the vault area each becomes (restricted ones never move)."""

STATUS_FOR_CASE: dict[str, str] = {
    "open": "active",
    "waiting_on_owner": "active",
    "waiting_on_third_party": "waiting",
    "scheduled": "waiting",
    "done": "done",
    "cancelled": "dropped",
}
STATUS_FOR_PROJECT: dict[str, str] = {
    "active": "active",
    "open": "active",
    "waiting": "waiting",
    "paused": "someday",
    "done": "done",
    "closed": "done",
    "cancelled": "dropped",
}
"""Project statuses were free text; anything not listed becomes ``active``."""

FOLDERS: dict[str, str] = {
    "cases": "notes/cases",
    "obligations": "notes/obligations",
    "assets": "notes/assets",
    "projects": "projects",
    "leads": "notes/leads",
}
NOTE_TYPES: dict[str, str] = {
    "cases": "task",
    "obligations": "obligation",
    "assets": "asset",
    "projects": "project",
    "leads": "note",
}
MAX_SLUG = 60

Row = Mapping[str, object]


class MigrationError(ValueError):
    """A row that can't become a note (restricted or unknown domain); names the table and id."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def slug(text: str, row_id: str) -> str:
    """A file name stem: lower-case ASCII letters and digits from ``text`` joined by single ``-``.

    Other characters (including non-ASCII) become separators; leading and trailing ``-`` are
    dropped; the result is cut to :data:`MAX_SLUG` characters (then trailing ``-`` dropped
    again) and gets ``"-" + row_id`` lower-cased, with the same character rules, appended so
    two rows never share a name. An empty text part gives just the id part. The result never
    starts with ``.`` or ``-`` and is never empty (an empty id part becomes ``"x"``).

    Args:
        text: The row's title or name.
        row_id: The row's primary key.

    Returns:
        The stem, without ``.md``.
    """
    # Convert text: lowercase, keep only ASCII alnum, replace others with -
    result = ""
    for ch in text.lower():
        if ch.isascii() and ch.isalnum():
            result += ch
        else:
            result += "-"
    # Collapse multiple separators
    result = re.sub(r"-+", "-", result)
    # Strip leading/trailing -
    result = result.strip("-")
    # Cut to MAX_SLUG
    if len(result) > MAX_SLUG:
        result = result[:MAX_SLUG]
        result = result.rstrip("-")
    # Build row_id part
    rid = row_id.lower()
    rid = re.sub(r"[^a-z0-9]", "-", rid).strip("-")
    if not rid:
        rid = "x"
    result = result + "-" + rid if result else rid
    # Never starts with . or -
    result = result.lstrip(".-")
    if not result:
        result = "x"
    return result


def front_matter(values: Mapping[str, str | int | None]) -> str:
    """Front matter text for ``values``: ``---``, one ``key: value`` line per key, ``---``.

    Keys keep their given order; ``None`` values are left out. Integers are written plainly.
    A string has newlines and carriage returns replaced by one space and surrounding spaces
    removed; it is then written as is, unless it is empty (left out), starts with one of
    ``[{&*!|>"'#`` or contains ``": "`` or ``" #"``, in which case it is wrapped in double
    quotes. The result ends with a newline after the closing ``---``.
    :func:`aiplatform.vault.notes.split_front_matter` must read every written value back
    exactly (after the newline replacement and stripping).

    Args:
        values: Front matter keys and values.

    Returns:
        The front matter block.
    """
    lines = ["---"]
    for key, val in values.items():
        if val is None:
            continue
        if isinstance(val, int):
            lines.append(f"{key}: {val}")
        else:
            s = str(val).replace("\n", " ").replace("\r", " ").strip()
            if not s:
                continue
            needs_quote = False
            if s[0] in "[{&*!|>\"'#" or ": " in s or " #" in s:
                needs_quote = True
            if needs_quote:
                lines.append(f'{key}: "{s}"')
            else:
                lines.append(f"{key}: {s}")
    lines.append("---")
    return "\n".join(lines) + "\n"


def render(table: str, row: Row, *, asset_slugs: Mapping[str, str]) -> tuple[str, str]:
    """One row as ``(rel, text)``: the note path inside the internal class folder, and its text.

    ``table`` is a key of :data:`FOLDERS`. The area is ``AREA_FOR_DOMAIN[row["domain"]]``; any
    other domain raises :class:`MigrationError`. ``rel`` is ``FOLDERS[table] + "/" +
    slug(title, id) + ".md"`` where the title is ``row["title"]`` (cases, obligations) or
    ``row["name"]`` (assets, projects, leads). The text is :func:`front_matter` of, in order:
    ``type`` (``NOTE_TYPES[table]``), ``area``, ``status`` (cases via
    :data:`STATUS_FOR_CASE`; projects via :data:`STATUS_FOR_PROJECT`, default ``active``;
    leads ``active`` unless their status is ``won`` or ``lost``, which give ``done``; none
    for obligations and assets), ``due`` (cases ``due``, obligations ``next_due``, projects
    ``due``; only the first 10 characters), ``next_action`` (cases), ``repeat`` (obligations
    ``rule``), ``lead_days`` (obligations), ``asset`` (obligations: ``asset_slugs[asset_id]``
    when ``asset_id`` is set and known), then ``updated`` (the row's ``updated`` cut to 16
    characters, when present). After it: a blank line, ``# <title>``, a blank line, and a
    body: cases and leads their ``notes`` or ``next_action`` text if any; assets a line per
    key of ``details_json`` (``- key: value``, keys sorted) plus ``- warranty_end: <date>`` and
    ``- odometer: <n>`` when set; then a last line ``Migrated from personal.db <table>
    <id>.``

    Args:
        table: The source table.
        row: The row, by column name.
        asset_slugs: Slug of each migrated asset by asset id.

    Returns:
        The note's path relative to the class folder and its full text.

    Raises:
        MigrationError: The row's domain is not one of :data:`AREA_FOR_DOMAIN`.
    """  # noqa: DOC502 written by queue task vm2-render
    _ = (table, row, asset_slugs)
    _not_written("vm2-render")
