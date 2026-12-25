"""Schedule helpers for vault obligation notes (spec vb3)."""

from __future__ import annotations

from datetime import date

from aiplatform.personal.recurrence import next_due, parse
from aiplatform.vault.notes import Note


def project_due(
    note: Note,
    *,
    start: date | None = None,
    last_done: date | None = None,
) -> date | None:
    """Return the next due date for an obligation note.

    Ignores non-obligation notes and notes with status done, dropped, or
    someday.  Preserves an explicit due date when no completion is recorded.
    For recurring items delegates to :func:`recurrence.next_due`.

    Args:
        note: A vault Note instance.
        start: The original start date for recurring items.
        last_done: The date the obligation was last completed.

    Returns:
        The next due date, or None when there is no next obligation.

    Raises:
        ValueError: A completed recurring obligation has no start anchor.
        RuleError: The note's repeat rule is invalid.
    """  # noqa: DOC503 RuleError comes from recurrence.parse
    if note.type != "obligation" or note.status in ("done", "dropped", "someday"):
        return None

    if last_done is None:
        if note.due is not None:
            return note.due
        if note.repeat is not None and start is not None:
            rule = parse(note.repeat)
            return next_due(rule, start)
        return None

    if note.repeat is None:
        return None
    if start is None:
        raise ValueError("completed recurring obligation requires start")

    rule = parse(note.repeat)
    return next_due(rule, start, last_done)
