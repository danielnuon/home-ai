"""The vault's share of the daily brief and weekly review, once the data has moved there.

Before the move (``vault.cutover.moved`` is False) both jobs read ``personal.db`` alone. After it,
cases, obligations and leads come from the vault service, while calendar events, approvals,
threads, renewals and rules still come from where they did. Every vault note belongs to the Owner:
notes carry no principal field.

Two known gaps after the move: a case that waited on the Owner is just ``active`` in the vault, so
the brief's nudges stop; and warranty dates still come from the frozen ``assets`` table, so one
changed in a note doesn't show in the weekly review. Queue tasks bv2 to bv4 write the bodies.
"""

import datetime as dt
from pathlib import Path
from typing import NoReturn

from aiplatform.aivault.client import DEFAULT_SOCKET
from aiplatform.personal.brief import Brief, Item
from aiplatform.personal.store import Records
from aiplatform.personal.weekly import WeeklyReview
from aiplatform.vault.notes import Note

VAULT_DOWN = Item("The vault did not answer, so its due items are missing", None, "vault")
"""Shown under approvals, like the gate's own line, so a gap is never silent."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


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
    _ = socket
    _not_written("bv2-brief-vault-source")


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
    _ = records
    _not_written("bv2-brief-vault-source")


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
    _ = brief, notes, today, owner
    _not_written("bv3-brief-add-notes")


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
    _ = review, notes, today
    _not_written("bv4-weekly-from-notes")
