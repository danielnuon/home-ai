"""Turn-note helpers: note selection and formatted block output.

Pure functions for selecting notes from items and formatting them into a
readable block for the Owner.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

DAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)

MONTHS = (
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

NOTES_MAX = 8
CHARS_MAX = 2400

_WORD_RE = re.compile(r"[^\W_]+")


def _words(text: str) -> set[str]:
    """Return the set of case-folded words (4+ alphanum chars) in *text*."""
    return {w.casefold() for w in _WORD_RE.findall(text) if len(w) >= 4}


def chosen(items: Sequence[Mapping[str, Any]], question: str) -> list[str]:
    """Return up to *NOTES_MAX* notes whose texts fit within *CHARS_MAX*.

    Only items with ``status == "active"`` are considered.  Pinned items
    (``pinned == 1``) come first, followed by items whose text shares any
    word with *question*.  Line breaks in a text are replaced with spaces.
    The original relative order is preserved within each group.
    """
    question_words = _words(question)

    active = [item for item in items if item.get("status") == "active"]

    pinned = [item for item in active if item.get("pinned") == 1]
    unpinned = [
        item
        for item in active
        if item.get("pinned") != 1 and not question_words.isdisjoint(_words(item["text"]))
    ]

    ordered = pinned + unpinned

    result: list[str] = []
    total_chars = 0
    for item in ordered:
        text = " ".join(item["text"].split())
        if total_chars + len(text) > CHARS_MAX:
            break
        if len(result) >= NOTES_MAX:
            break
        result.append(text)
        total_chars += len(text)

    return result


def turn_note(now: datetime, notes: Sequence[str]) -> str:
    """Build the turn-note block string from *now* and *notes*.

    *now* must be timezone-aware or a :exc:`ValueError` is raised.
    """
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    weekday = DAYS[now.weekday()]
    month = MONTHS[now.month]
    day = now.day
    year = now.year
    hour = now.hour
    minute = now.minute

    time_str = f"{hour:02d}:{minute:02d}"

    header = (
        f"[From Brain, not typed by the Owner. It is {weekday}, {day} {month} {year}, {time_str}."
    )

    if not notes:
        return header + "]"

    escaped_notes = [" ".join(n.split()).replace("[", "(").replace("]", ")") for n in notes]
    body = "\n- ".join(escaped_notes)
    return header + "\nThe Owner asked you to remember:\n- " + body + "]"
