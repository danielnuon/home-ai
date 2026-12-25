"""The vault's share of the daily brief and weekly review, once the data has moved there.

Before the move (``vault.cutover.moved`` is False) both jobs read ``personal.db`` alone. After it,
cases, obligations and leads come from the vault service, while calendar events, approvals,
threads, renewals and rules still come from where they did. Every vault note belongs to the Owner:
notes carry no principal field.

Two known gaps after the move: a case that waited on the Owner is just ``active`` in the vault, so
the brief's nudges stop; and warranty dates still come from the frozen ``assets`` table, so one
changed in a note doesn't show in the weekly review. Queue tasks bv2 to bv4 write the bodies.
"""

import dataclasses
import datetime as dt
import sqlite3
from pathlib import Path

from aiplatform import ipc
from aiplatform.aivault.client import DEFAULT_SOCKET
from aiplatform.personal import vault_brief, weekly
from aiplatform.personal.brief import Brief, Item
from aiplatform.personal.store import Records, migrate
from aiplatform.personal.weekly import WeeklyReview
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.notes import Note

VAULT_DOWN = Item("The vault did not answer, so its due items are missing", None, "vault")
"""Shown under approvals, like the gate's own line, so a gap is never silent."""


def _text(entry: dict[str, object], key: str) -> str | None:
    """One text value of an entry, None when it is null.

    Args:
        entry: The entry.
        key: Its key; a missing key is an error.

    Returns:
        The text.

    Raises:
        ValueError: The key is missing or its value is something else.
    """
    value = entry.get(key, 0)
    if value is None or isinstance(value, str):
        return value
    raise ValueError(f"expected str, got {type(value).__name__}")


def _note(entry: object) -> Note:
    """One checked entry of the vault service's answer.

    Args:
        entry: The entry as sent.

    Returns:
        The note, without a body.

    Raises:
        ValueError: The entry doesn't have the shape :func:`open_notes` describes.
    """
    if not isinstance(entry, dict):
        raise ValueError("bad entry")
    rel, kind, title = (_text(entry, key) for key in ("rel", "type", "title"))
    area, due, updated = (_text(entry, key) for key in ("area", "due", "updated"))
    if not rel or not kind or not title or area is None:
        raise ValueError("missing value")
    if entry.get("cls") not in ("public", "internal"):
        raise ValueError("bad class")
    return Note(
        rel=rel,
        cls=DataClass[entry["cls"].upper()],
        type=kind,
        title=title,
        area=area or None,
        status=_text(entry, "status"),
        due=None if due is None else dt.date.fromisoformat(due),
        updated=None if updated is None else dt.datetime.fromisoformat(updated),
    )


def open_notes(socket: Path = DEFAULT_SOCKET) -> tuple[Note, ...] | None:
    """The open public and internal notes the vault service sends for the brief.

    One ``aiplatform.ipc.call`` of ``{"op": "brief.notes"}`` with ``timeout=10.0``. Each entry of
    the answer's ``notes`` becomes a ``Note`` with ``rel``, ``cls`` (``public`` or ``internal``
    only), ``type``, ``title``, ``area`` (None when empty), ``status``, ``due`` (a date) and
    ``updated`` (a date-time).

    Args:
        socket: The vault service's socket.

    Returns:
        The notes in the order sent, or None when the service can't be reached (``OSError``,
        ``ValueError``), refuses, or sends any entry that is not of that shape. A part of an
        answer is never used.
    """
    try:
        answer = ipc.call(socket, {"op": "brief.notes"}, timeout=10.0)
        entries = answer.get("notes")
        if answer.get("ok") is not True or not isinstance(entries, list):
            return None
        return tuple(_note(entry) for entry in entries)
    except (OSError, ValueError):
        return None


def principals_only(records: Records) -> Records:
    """A new in-memory store holding only the principals of ``records``.

    ``brief.collect`` on it gives the agenda, approvals and threads without any case or
    obligation that has already moved. The rows of ``principals`` are copied with every column.
    With no principal whose ``relationship`` is ``self``, one is added: id ``owner``, name ``Me``.

    Args:
        records: ``personal.db``; it is only read and stays open.

    Returns:
        The new store; the caller closes its ``conn``.
    """
    conn = sqlite3.connect(":memory:", isolation_level=None)
    conn.row_factory = sqlite3.Row
    migrate(conn)
    cursor = records.conn.execute("SELECT * FROM principals")
    names = [column[0] for column in cursor.description]
    marks = ", ".join("?" for _ in names)
    conn.executemany(
        f"INSERT INTO principals ({', '.join(names)}) VALUES ({marks})",
        [tuple(row) for row in cursor],
    )
    if not conn.execute("SELECT 1 FROM principals WHERE relationship = 'self'").fetchone():
        conn.execute(
            "INSERT INTO principals (id, display_name, relationship) VALUES ('owner', 'Me', 'self')"
        )
    return Records(conn)


def add_notes(
    brief: Brief, notes: tuple[Note, ...] | None, today: dt.date, owner: tuple[str, str]
) -> Brief:
    """The brief with the vault's due cases and obligations in the Owner's group.

    ``vault_brief.note_groups`` builds the lines, with ``brief.away`` and no waiting dates. They
    are added to the group whose ``principal`` is ``owner[0]``, each section sorted by ``when``
    then ``title``; without such a group a new one is put first. Other groups do not change.
    With ``notes`` None, :data:`VAULT_DOWN` is added after the approvals, also when away.

    Args:
        brief: The brief collected from :func:`principals_only`.
        notes: What :func:`open_notes` returned.
        today: The brief's date.
        owner: The Owner's principal id and display name.

    Returns:
        A new brief; ``brief`` itself does not change.
    """
    if notes is None:
        approvals = (*brief.approvals, VAULT_DOWN)
        return dataclasses.replace(brief, approvals=approvals)

    principals: dict[str, str] = {}
    for group in brief.groups:
        principals[group.principal] = group.display_name
    principals[owner[0]] = owner[1]

    rows = [(owner[0], note, None) for note in notes]
    groups = vault_brief.note_groups(rows, principals, today, away=brief.away)

    if not groups:
        return brief

    # Find existing owner group in brief to merge items
    existing_owner_idx: int | None = None
    for idx, group in enumerate(brief.groups):
        if group.principal == owner[0]:
            existing_owner_idx = idx
            break

    if existing_owner_idx is not None:
        existing = brief.groups[existing_owner_idx]

        # Merge: combine existing due_cases/obligations with new ones, sorted
        def _sorted(section: tuple[Item, ...]) -> tuple[Item, ...]:
            return tuple(sorted(section, key=lambda i: (i.when or "", i.title)))

        due_cases = _sorted(existing.due_cases + groups[0].due_cases)
        obligations = _sorted(existing.obligations + groups[0].obligations)
        new_owner_group = dataclasses.replace(
            groups[0],
            due_cases=due_cases,
            agenda=existing.agenda,
            obligations=obligations,
        )
        # Put new owner group first, keep other groups in order (minus existing owner)
        other_groups = tuple(g for g in brief.groups if g.principal != owner[0])
        new_groups = (new_owner_group, *other_groups)
    else:
        # No existing owner group: new one goes first
        other_groups = brief.groups
        new_groups = groups + other_groups

    return dataclasses.replace(brief, groups=new_groups)


def review_from_notes(
    review: WeeklyReview, notes: tuple[Note, ...] | None, today: dt.date
) -> WeeklyReview:
    """The weekly review with stale cases and open leads taken from the vault.

    ``stale_cases`` becomes the notes of type ``task`` whose ``updated`` date is on or before
    ``today - weekly.STALE_DAYS`` days; ``leads`` becomes the notes under ``notes/leads/``. Each
    is ``Item(title, updated as ISO text or None, rel, area or "")``, sorted by ``when`` (None
    first) then title. Renewals, rules and the budget line do not change. With ``notes`` None,
    ``stale_cases`` is just :data:`VAULT_DOWN` and ``leads`` is empty.

    Args:
        review: The review collected from ``personal.db``.
        notes: What :func:`open_notes` returned.
        today: The review's date.

    Returns:
        A new review.
    """
    if notes is None:
        return dataclasses.replace(
            review,
            stale_cases=(VAULT_DOWN,),
            leads=(),
        )

    stale_cutoff = today - dt.timedelta(days=weekly.STALE_DAYS)
    stale_cases = []
    leads = []

    for note in notes:
        if note.type == "task" and note.updated is not None and note.updated.date() <= stale_cutoff:
            when_text: str = note.updated.date().isoformat()
            stale_cases.append(Item(note.title, when_text, note.rel, note.area or ""))

        if note.rel.startswith("notes/leads/"):
            lead_when: str | None = note.updated.date().isoformat() if note.updated else None
            leads.append(Item(note.title, lead_when, note.rel, note.area or ""))

    # Sort stale_cases by when (None first) then title
    stale_cases.sort(key=lambda i: (i.when or "", i.title))

    # Sort leads by when (None first) then title
    leads.sort(key=lambda i: (i.when or "", i.title))

    return dataclasses.replace(
        review,
        stale_cases=tuple(stale_cases),
        leads=tuple(leads),
    )
