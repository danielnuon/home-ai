"""Mirror cases and obligations into Reminders lists (spec 20.16)."""

from dataclasses import dataclass

from aiplatform.personal.bridge import PLATFORM_LIST_PREFIX, Reminder

KEY_PREFIX = "platform-key: "


def list_name(display_name: str) -> str:
    """Return the platform list name for a display name."""
    return PLATFORM_LIST_PREFIX + display_name


def key_of(reminder: Reminder) -> str | None:
    """Return the key from the reminder's notes, or None (an empty key counts as none)."""
    for line in reminder.notes.splitlines():
        if line.startswith(KEY_PREFIX):
            return line[len(KEY_PREFIX) :].strip() or None
    return None


@dataclass(frozen=True)
class Wanted:
    """A reminder the platform wants to mirror."""

    key: str
    list: str
    title: str
    due: str | None


@dataclass(frozen=True)
class Plan:
    """The plan for upserts, deletes and completed items."""

    upserts: tuple[Reminder, ...]
    deletes: tuple[str, ...]
    completed: tuple[str, ...]


def _platform(existing: list[Reminder]) -> tuple[dict[str, Reminder], list[str]]:
    """Return (first-per-key dict, duplicate ids to delete)."""
    seen: dict[str, Reminder] = {}
    dup_ids: list[str] = []
    for r in existing:
        if not r.list.startswith(PLATFORM_LIST_PREFIX):
            continue
        k = key_of(r)
        if k is None:
            continue
        if k in seen:
            dup_ids.append(r.id)
        else:
            seen[k] = r
    return seen, dup_ids


def _for_wanted(item: Wanted, current: Reminder | None) -> tuple[Reminder | None, str | None]:
    """Return (upsert reminder or None, completed key or None)."""
    if current is None:
        new = Reminder(
            id="",
            list=item.list,
            title=item.title,
            due=item.due,
            completed=False,
            notes=KEY_PREFIX + item.key,
        )
        return new, None
    if current.completed:
        return None, item.key
    if current.list != item.list or current.title != item.title or current.due != item.due:
        changed = Reminder(
            id=current.id,
            list=item.list,
            title=item.title,
            due=item.due,
            completed=False,
            notes=current.notes,
        )
        return changed, None
    return None, None


def _dedupe(wanted: list[Wanted]) -> dict[str, Wanted]:
    """Return the wanted items by key, first occurrence winning, in input order.

    Args:
        wanted: The items the platform wants mirrored.

    Returns:
        The items by key.

    Raises:
        ValueError: An item names a list outside the platform lists.
    """
    by_key: dict[str, Wanted] = {}
    for w in wanted:
        if not w.list.startswith(PLATFORM_LIST_PREFIX):
            raise ValueError(f"{w.list!r} is not a platform list")
        by_key.setdefault(w.key, w)
    return by_key


def plan(wanted: list[Wanted], existing: list[Reminder]) -> Plan:
    """Compute the mirror plan for wanted items against existing reminders.

    Deletes list the open platform reminders that are no longer wanted, in the order of
    ``existing``, followed by the ids of duplicate keyed reminders.

    Args:
        wanted: The items the platform wants mirrored; each must name a platform list.
        existing: What the Reminders lists hold now.

    Returns:
        The upserts, deletes and completed keys.
    """
    by_key = _dedupe(wanted)
    platform_map, dup_ids = _platform(existing)

    upserts: list[Reminder] = []
    completed: list[str] = []
    for item in by_key.values():
        upsert, comp_key = _for_wanted(item, platform_map.get(item.key))
        if upsert is not None:
            upserts.append(upsert)
        if comp_key is not None:
            completed.append(comp_key)

    deletes = [r.id for k, r in platform_map.items() if k not in by_key and not r.completed]
    deletes.extend(dup_ids)
    return Plan(upserts=tuple(upserts), deletes=tuple(deletes), completed=tuple(completed))
