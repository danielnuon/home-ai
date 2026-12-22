"""Vault brief line generation for note records.

Extracts brief items from a single authorized Note record.
"""

from __future__ import annotations

from datetime import date, timedelta

from aiplatform.personal.brief import LOOKAHEAD_DAYS, NUDGE_DAYS, Item
from aiplatform.vault.notes import Note

_CLOSED = ("done", "dropped", "someday")


def note_lines(
    note: Note,
    today: date,
    *,
    waiting_since: date | None = None,
) -> tuple[tuple[str, Item], ...]:
    """Return brief items for a single note.

    Args:
        note: An already authorized Note record.
        today: The brief's date.
        waiting_since: Explicit waiting-on-Owner date, if any.

    Returns:
        A tuple of (section, Item) pairs.
    """
    results: list[tuple[str, Item]] = []

    if note.type in _CLOSED:
        return ()

    if note.type == "task":
        if note.due is not None and note.due <= today:
            results.append(
                (
                    "due_cases",
                    Item(
                        title=note.title,
                        when=note.due.isoformat(),
                        ref=note.rel.split("/")[-1],
                        domain=note.area or "",
                    ),
                )
            )
        if waiting_since is not None and (today - waiting_since).days >= NUDGE_DAYS:
            results.append(
                (
                    "nudges",
                    Item(
                        title=note.title,
                        when=waiting_since.isoformat(),
                        ref=note.rel.split("/")[-1],
                        domain=note.area or "",
                    ),
                )
            )

    elif note.type == "obligation":
        if note.due is not None and note.due <= today + timedelta(days=LOOKAHEAD_DAYS):
            results.append(
                (
                    "obligations",
                    Item(
                        title=note.title,
                        when=note.due.isoformat(),
                        ref=note.rel.split("/")[-1],
                        domain=note.area or "",
                    ),
                )
            )

    return tuple(results)
