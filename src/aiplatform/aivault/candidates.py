"""Which notes are worth a look: fixed rules over the vault index, no model (spec v2 15.2).

The rules only choose what Atlas looks at. They run inside aivault, on the public and internal
indexes, so the suggestions job never searches the vault itself. Queue tasks ag5 and ag6 write
the bodies; the docstrings and constants are the contract (pinned in
``test_pivot_contracts.py``).
"""

import math
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date
from typing import NamedTuple

from aiplatform.aivault import suggested_edits
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.notes import NoteError, split_front_matter

RULES = (
    "waiting",
    "overdue",
    "obligation",
    "no_next_step",
    "quiet",
    "quick_note",
    "due_soon",
    "watch",
)
"""The rules in order. A note counts for the first one it matches."""
PER_RULE = 4
MAX_CANDIDATES = 20
DUE_SOON_DAYS = 3
QUIET_DAYS = 21
"""A project with no change for this many days is quiet."""
WATCH_DAYS = 7
"""A watch list match counts only while the note changed this recently, so it isn't shown for
ever."""
WATCH_LINES = 20
WATCH_HITS = 10


@dataclass(frozen=True)
class Candidate:
    """One note worth a look and why, in words from code."""

    rule: str
    cls: DataClass
    rel: str
    title: str
    area: str
    """The area slug, or ``""``."""
    detail: str


class _Row(NamedTuple):
    """What the rules read of one note, in the order of :data:`_SELECT`."""

    rel: str
    type: str
    title: str
    area: str | None
    status: str | None
    due: str | None
    next_action: str | None
    lead_days: int | None
    mtime: float


_SELECT = "SELECT rel, type, title, area, status, due, next_action, lead_days, mtime FROM notes"
_DAY = 86_400


def _late(row: _Row, today: date) -> tuple[str, str] | None:
    """The first of ``waiting``, ``overdue`` and ``obligation`` that matches, with its detail."""
    if row.due is None or row.status in {"done", "dropped"}:
        return None
    days_left = (date.fromisoformat(row.due) - today).days
    if row.status == "waiting" and days_left < 0:
        return "waiting", f"waiting since {row.due}"
    if row.type in {"project", "task", "obligation"} and days_left < 0:
        return "overdue", f"was due {row.due}"
    if row.type == "obligation" and days_left <= (row.lead_days or 0):
        return "obligation", f"due {row.due}"
    return None


def _stuck(row: _Row, now: float) -> tuple[str, str] | None:
    """The first of ``no_next_step`` and ``quiet`` that matches, with its detail."""
    if row.type != "project" or row.status not in {"active", "waiting"}:
        return None
    if row.status == "active" and not row.next_action:
        return "no_next_step", "no next step"
    days = int((now - row.mtime) // _DAY)
    return ("quiet", f"no change for {days} days") if days >= QUIET_DAYS else None


def _soon(row: _Row, today: date) -> tuple[str, str] | None:
    """The rule ``due_soon`` with its detail, for a row :func:`_late` didn't take."""
    if row.due is None or row.type not in {"project", "task"} or row.status in {"done", "dropped"}:
        return None
    if (date.fromisoformat(row.due) - today).days > DUE_SOON_DAYS:
        return None
    return "due_soon", f"due {row.due}"


def _rule(row: _Row, today: date, now: float) -> tuple[str, str] | None:
    """The first rule but ``watch`` that a note matches, with its detail."""
    if row.rel.startswith("captures/"):
        return "quick_note", "a quick note, not filed yet"
    return _late(row, today) or _stuck(row, now) or _soon(row, today)


def watch_terms(text: str) -> list[str]:
    r"""The search words of the watch list.

    Each line that starts with ``- `` is one thing to look out for. The words before its first
    ``:`` are searched for, all of them; what follows is a remark for the model. A line without a
    ``:`` is searched for whole. Blank ones are left out, and only the first :data:`WATCH_LINES`
    count.

    Args:
        text: The watch list note, front matter included, or ``""``.

    Returns:
        The words, one entry per line, stripped.
    """
    try:
        _, body, _ = split_front_matter(text)
    except NoteError:  # the indexer already reports the note, and none of it can be trusted
        return []
    entries = [line[2:].split(":")[0].strip() for line in body.splitlines() if line[:2] == "- "]
    return [entry for entry in entries if entry][:WATCH_LINES]


def find(  # noqa: PLR0913 -- one class's index and what the rules compare with
    index: Index,
    cls: DataClass,
    *,
    today: date,
    now: float,
    watch: Sequence[str],
    skip: Collection[str],
) -> list[Candidate]:
    """The notes of one class that match a rule, in the order of :data:`RULES`, then by ``rel``.

    Notes in ``drafts/``, notes in ``skip`` and the watch list itself (``WATCH_NOTE`` in
    ``suggested_edits``, any letter case) never count. A note in ``captures/`` counts only for
    ``quick_note``. "Open" is any status but ``done`` and ``dropped``, or none.

    - ``waiting``: status ``waiting`` and a ``due`` before today. ``waiting since <due>``.
    - ``overdue``: an open project, task or obligation with a ``due`` before today. ``was due
      <due>``.
    - ``obligation``: an open obligation whose ``due`` minus ``lead_days`` (missing: 0) is today
      or earlier. ``due <due>``.
    - ``no_next_step``: a project with status ``active`` and no ``next_action``. ``no next step``.
    - ``quiet``: a project with status ``active`` or ``waiting`` whose file last changed
      :data:`QUIET_DAYS` days ago or more. ``no change for <n> days``.
    - ``quick_note``: any note in ``captures/``. ``a quick note, not filed yet``.
    - ``due_soon``: an open project or task due today to :data:`DUE_SOON_DAYS` days from today.
      ``due <due>``.
    - ``watch``: ``index.search(words, WATCH_HITS)`` for each entry of ``watch``, for notes that
      changed at most :data:`WATCH_DAYS` days ago. ``on your watch list: <words>``, for the first
      entry that matches.

    Dates are written ``YYYY-MM-DD``. SQL uses ``?`` parameters only.

    Args:
        index: The class's index; the caller holds its lock.
        cls: The class.
        today: The date to compare with.
        now: Seconds since the epoch, to compare with a note's ``mtime``.
        watch: From :func:`watch_terms`.
        skip: Paths to leave out.

    Returns:
        The candidates, each note once.
    """
    watch_note = suggested_edits.WATCH_NOTE.casefold()
    rows = {
        row.rel: row
        for row in map(_Row._make, index.conn.execute(_SELECT))
        if not row.rel.startswith("drafts/")
        and row.rel not in skip
        and row.rel.casefold() != watch_note
    }
    matches = {rel: match for rel, row in rows.items() if (match := _rule(row, today, now))}
    for words in watch:
        for hit in index.search(words, WATCH_HITS):
            row = rows.get(hit.rel)
            if row and hit.rel not in matches and now - row.mtime <= WATCH_DAYS * _DAY:
                matches[hit.rel] = "watch", f"on your watch list: {words}"
    found = [
        Candidate(rule, cls, rel, rows[rel].title, rows[rel].area or "", detail)
        for rel, (rule, detail) in matches.items()
    ]
    return sorted(found, key=lambda one: (RULES.index(one.rule), one.rel))


def pick(found: Sequence[Candidate], turn: int) -> list[Candidate]:
    """At most :data:`MAX_CANDIDATES` of the candidates, with something from every rule.

    For each rule the candidates keep their order and split into pages of :data:`PER_RULE`; the
    page is ``turn`` modulo the number of pages, so notes the model passed over make room for
    others on the next run. Then the rules take turns, in the order of :data:`RULES`: the first of
    each page, then the second, and so on.

    Args:
        found: From :func:`find`, all classes together.
        turn: A number that goes up by one with every run, never negative.

    Returns:
        The chosen candidates.
    """
    pages: list[list[Candidate]] = []
    for rule in RULES:
        mine = [one for one in found if one.rule == rule]
        if mine:
            start = turn % math.ceil(len(mine) / PER_RULE) * PER_RULE
            pages.append(mine[start : start + PER_RULE])
    taken = [page[place] for place in range(PER_RULE) for page in pages if place < len(page)]
    return taken[:MAX_CANDIDATES]
