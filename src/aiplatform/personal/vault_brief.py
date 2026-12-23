"""Vault brief line generation for note records.

Extracts brief items from a single authorized Note record.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import date, timedelta

from aiplatform.personal.brief import LOOKAHEAD_DAYS, NUDGE_DAYS, Group, Item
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

    if note.status in _CLOSED:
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


def note_groups(
    rows: Iterable[tuple[str, Note, date | None]],
    principals: Mapping[str, str],
    today: date,
    *,
    away: bool = False,
) -> tuple[Group, ...]:
    """Group vault brief items by explicitly assigned principal.

    Args:
        rows: An iterable of (principal_id, Note, waiting_since) tuples.
        principals: Mapping from principal id to display name.
        today: The brief's date.
        away: When True keep only due_cases.

    Returns:
        A tuple of Group objects ordered by principals mapping, omitting empty groups.

    Raises:
        ValueError: A principal id is blank, unknown, or a (note.cls, note.rel) pair
            is repeated.
    """
    seen: set[tuple[object, str]] = set()
    # Collect items per principal: principal_id -> section -> list[Item]
    per_principal: dict[str, dict[str, list[Item]]] = defaultdict(lambda: defaultdict(list))

    for principal_id, note, waiting_since in rows:
        # Validate principal id
        if not principal_id or not principal_id.strip():
            raise ValueError("blank principal id")
        if principal_id not in principals:
            raise ValueError(f"unknown principal id: {principal_id!r}")

        # Check for duplicate (note.cls, note.rel)
        key = (note.cls, note.rel)
        if key in seen:
            raise ValueError(f"duplicate note: {key!r}")
        seen.add(key)

        # Get lines from note_lines
        lines = note_lines(note, today, waiting_since=waiting_since)

        for section, item in lines:
            per_principal[principal_id][section].append(item)

    # Build groups in principals mapping order
    groups: list[Group] = []
    for pid, display_name in principals.items():
        sections = per_principal.get(pid, {})
        # When away, keep only due_cases
        if away:
            sections = {"due_cases": sections.get("due_cases", [])}

        # Sort each section by (when or "", title, ref)
        sorted_sections: dict[str, tuple[Item, ...]] = {}
        for section_name, items in sections.items():
            sorted_sections[section_name] = tuple(
                sorted(items, key=lambda i: (i.when or "", i.title, i.ref))
            )

        group = Group(
            principal=pid,
            display_name=display_name,
            due_cases=sorted_sections.get("due_cases", ()),
            obligations=sorted_sections.get("obligations", ()),
            nudges=sorted_sections.get("nudges", ()),
        )
        if not group.empty():
            groups.append(group)

    return tuple(groups)
