"""Which notes are worth a look: fixed rules over the vault index, no model (spec v2 15.2).

The rules only choose what Atlas looks at. They run inside aivault, on the public and internal
indexes, so the suggestions job never searches the vault itself. Queue tasks ag5 and ag6 write
the bodies; the docstrings and constants are the contract (pinned in
``test_pivot_contracts.py``).
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date
from typing import NoReturn

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index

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


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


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
    _ = text
    _not_written("ag5-candidate-rules")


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
    _ = index, cls, today, now, watch, skip
    _not_written("ag5-candidate-rules")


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
    _ = found, turn
    _not_written("ag6-candidate-pick")
