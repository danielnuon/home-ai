"""Turning ``personal.db`` internal rows into vault notes (spec v2 sections 7.4 and 10, Phase 2).

Pure functions only: rows in, ``(rel, text)`` out. Writing the files, the dry run and the
row-for-row count check are Claude's, through the vault service. Every note produced must
read back through :func:`aiplatform.vault.notes.parse_note` to the same values (tests check
it). Queue tasks vm1-vm3 write the bodies.
"""

import re
from collections.abc import Mapping

from aiplatform.vault import notes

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
MAX_SLUG = 31
"""31 + "-" + a 32-character id is 64, the longest ``asset`` a note may name."""
KEPT: dict[str, tuple[str, ...]] = {
    "cases": (
        "principal", "status", "due", "assignee", "source", "expected_amount", "links_json",
        "thread_id", "created", "updated",
    ),
    "obligations": ("principal", "next_due", "last_done", "asset_id", "document_id"),
    "assets": ("principal", "kind"),
    "projects": ("principal", "status", "due", "client_contact_id", "created", "updated"),
    "leads": ("principal", "status", "contact_id", "created", "updated"),
}  # fmt: skip
"""Columns with no front matter key, or whose front matter value is coarser than the column.

:func:`render` writes them in the note's body so moving a row loses nothing.
"""

Row = Mapping[str, object]


class MigrationError(ValueError):
    """A row that can't become a note (restricted or unknown domain); names the table and id."""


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


def _kept_lines(table: str, row: Row) -> list[str]:
    """Build ``- column: value`` lines for KEPT columns present in the row.

    Only includes columns that are in the row, not None, not empty string,
    and for links_json, not an empty dict. Values are collapsed to single
    spaces.
    """
    lines: list[str] = []
    for col in KEPT[table]:
        if col not in row:
            continue
        val = row[col]
        if val is None or val == "":
            continue
        if col == "links_json" and isinstance(val, dict) and len(val) == 0:
            continue
        lines.append(f"- {col}: {' '.join(str(val).split())}")
    return lines


def _status_for(table: str, row: Row) -> str | None:
    """Return the status string for a row, or None."""
    if table == "cases":
        return STATUS_FOR_CASE.get(str(row["status"]), str(row["status"]))
    if table == "projects":
        st = str(row["status"]).strip().lower()
        return STATUS_FOR_PROJECT.get(st, "active")
    if table == "leads":
        st = str(row["status"]).strip().lower()
        if st in ("won", "lost", "closed"):
            return "done"
        return "active"
    return None


def _due_for(table: str, row: Row) -> str | None:
    """Return the due date string (first 10 chars) for a row, or None."""
    if table == "cases" and "due" in row:
        due = row["due"]
        if due is not None:
            return str(due)[:10]
    if table == "obligations" and "next_due" in row:
        next_due = row["next_due"]
        if next_due is not None:
            return str(next_due)[:10]
    if table == "projects" and "due" in row:
        due = row["due"]
        if due is not None:
            return str(due)[:10]
    return None


def _body_for(table: str, row: Row) -> str:
    """Return the body text for a row."""
    if table in ("cases", "leads"):
        notes_text = row.get("notes")
        if notes_text is None:
            notes_text = row.get("next_action")
        if notes_text:
            return str(notes_text) + "\n"
    if table == "assets":
        parts: list[str] = []
        details = row.get("details_json")
        if details and isinstance(details, dict):
            for dk in sorted(details):
                k = " ".join(str(dk).split())
                v = " ".join(str(details[dk]).split())
                parts.append(f"- {k}: {v}")
        if "warranty_end" in row and row["warranty_end"] is not None:
            parts.append(f"- warranty_end: {row['warranty_end']}")
        if "odometer" in row and row["odometer"] is not None:
            parts.append(f"- odometer: {row['odometer']}")
        if parts:
            return "\n".join(parts) + "\n"
    return ""


def _fm_base(table: str, row: Row) -> dict[str, str | int | None]:
    """Build the base front matter dict (type, area, status, due, next_action, updated)."""
    domain = row["domain"]
    if domain not in AREA_FOR_DOMAIN:
        raise MigrationError(f"restricted domain {domain!r} in {table}")
    area = AREA_FOR_DOMAIN[domain]
    fm: dict[str, str | int | None] = {
        "type": NOTE_TYPES[table],
        "area": area,
    }
    st = _status_for(table, row)
    if st is not None:
        fm["status"] = st
    d = _due_for(table, row)
    if d is not None:
        fm["due"] = d
    if table == "cases" and "next_action" in row:
        na = row["next_action"]
        if na is not None:
            fm["next_action"] = str(na)[: notes.MAX_VALUE_CHARS]
    if "updated" in row:
        upd = row["updated"]
        if upd is not None:
            fm["updated"] = str(upd)[:16]
    return fm


def _fm_obligations(row: Row, asset_slugs: Mapping[str, str]) -> dict[str, str | int | None]:
    """Build the obligation-specific front matter fields."""
    fm: dict[str, str | int | None] = {}
    if "rule" in row:
        rule = row["rule"]
        if rule is not None:
            fm["repeat"] = str(rule)
    lead = row.get("lead_days")
    if isinstance(lead, int) and not isinstance(lead, bool):
        fm["lead_days"] = lead
    if "asset_id" in row:
        aid = row["asset_id"]
        if aid is not None:
            aid_str = str(aid)
            if aid_str and aid_str in asset_slugs:
                fm["asset"] = asset_slugs[aid_str]
    return fm


def render(table: str, row: Row, *, asset_slugs: Mapping[str, str]) -> tuple[str, str]:
    """One row as ``(rel, text)``: the note path inside the internal class folder, and its text.

    ``table`` is a key of :data:`FOLDERS`. The area is ``AREA_FOR_DOMAIN[row["domain"]]``; any
    other domain raises :class:`MigrationError`. ``rel`` is ``FOLDERS[table] + "/" +
    slug(title, id) + ".md"`` where the title is ``row["title"]`` (cases, obligations) or
    ``row["name"]`` (assets, projects, leads). The text is :func:`front_matter` of, in order:
    ``type`` (``NOTE_TYPES[table]``), ``area``, ``status`` (cases via
    :data:`STATUS_FOR_CASE`; projects via :data:`STATUS_FOR_PROJECT`, default ``active``;
    leads ``active`` unless their status is ``won``, ``lost`` or ``closed``, which give
    ``done``; project and lead statuses are compared stripped and in lower case; none for
    obligations and assets), ``due`` (cases ``due``, obligations ``next_due``, projects
    ``due``; only the first 10 characters), ``next_action`` (cases), ``repeat`` (obligations
    ``rule``), ``lead_days`` (obligations), ``asset`` (obligations: ``asset_slugs[asset_id]``
    when ``asset_id`` is set and known), then ``updated`` (the row's ``updated`` cut to 16
    characters, when present). After it: a blank line, ``# <title>``, a blank line, and a
    body: cases and leads their ``notes`` or ``next_action`` text if any; assets a line per
    key of ``details_json`` (``- key: value``, keys sorted, every run of whitespace in a key or
    value as one space) plus ``- warranty_end: <date>`` and
    ``- odometer: <n>`` when set; then, for every table, a ``- <column>: <value>`` line for each
    column of :data:`KEPT` that is present, not None and not ``""``, in that order (every run of
    whitespace in the value becomes one space; ``links_json`` equal to ``{}`` is left out);
    then a last line ``Migrated from personal.db <table> <id>.`` Every run of whitespace in
    the title becomes one space, and ``next_action`` in the front matter is cut to
    :data:`aiplatform.vault.notes.MAX_VALUE_CHARS` characters (the body keeps it whole).

    Args:
        table: The source table.
        row: The row, by column name.
        asset_slugs: Slug of each migrated asset by asset id.

    Returns:
        The note's path relative to the class folder and its full text.

    Raises:
        MigrationError: The row's domain is not one of :data:`AREA_FOR_DOMAIN`.
    """
    domain = row["domain"]
    if domain not in AREA_FOR_DOMAIN:
        raise MigrationError(f"restricted domain {domain!r} in {table}")
    row_id = str(row["id"])
    title_text = str(row["title"]) if table in ("cases", "obligations") else str(row["name"])
    title = " ".join(title_text.split())
    rel = FOLDERS[table] + "/" + slug(title, row_id) + ".md"
    fm = _fm_base(table, row)
    if table == "obligations":
        fm.update(_fm_obligations(row, asset_slugs))
    text = front_matter(fm)
    text += "\n# " + title + "\n\n"
    body = _body_for(table, row)
    if body:
        text += body
    else:
        text += "\n"
    kept = _kept_lines(table, row)
    if kept:
        text += "\n" + "\n".join(kept)
    text += "\nMigrated from personal.db " + table + " " + row_id + "."
    return rel, text
